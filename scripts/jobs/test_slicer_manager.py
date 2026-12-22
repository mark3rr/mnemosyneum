"""Offline tests for ADR-0201. Run python3 -IB scripts/jobs/test_slicer_manager.py.

Generate closed STL meshes in memory and mock the isolated slicer boundary.
No printer, container, model file or third-party library is required.
"""
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import slicer_manager as manager


def tetrahedron(width=12, depth=20, height=8):
    """Offset every axis so measuring from the origin gives the wrong answer."""
    a = (-3, 5, -4)
    b = (a[0] + width, a[1], a[2])
    c = (a[0], a[1] + depth, a[2])
    d = (a[0], a[1], a[2] + height)
    faces = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    header = struct.pack("<80sI", b"test mesh", len(faces))
    return header + b"".join(struct.pack("<12fH", 0, 0, 0, *p, *q, *r, 0)
                             for p, q, r in faces)


class SlicerManagerTests(unittest.TestCase):
    def setUp(self):
        self.profile = manager.catalog()["profiles"][0]
        self.settings = {"profile": self.profile["id"], "layer": 0.2, "infill": 15,
                         "supports": False, "brim": False, "scale": 1.0}

    def test_dashboard_profiles(self):
        catalog = manager.catalog()
        self.assertIsInstance(catalog["available"], bool)
        profiles = catalog["profiles"]
        self.assertEqual(len(profiles), len({p["id"] for p in profiles}))
        for profile in profiles:
            self.assertTrue(profile["label"])
            for axis in ("width", "depth", "height", "nozzle"):
                self.assertGreater(profile[axis], 0)
            manager._settings(dict(self.settings, profile=profile["id"]))

    def test_valid_boundaries(self):
        for layer in (0.12, 0.2, 0.28):
            for infill, scale in ((0, 0.1), (100, 3.0)):
                with self.subTest(layer=layer, infill=infill, scale=scale):
                    manager._settings(dict(self.settings, layer=layer, infill=infill,
                                           scale=scale, supports=True, brim=True))

    def test_rejects_unknown_options_and_wrong_json_types(self):
        invalid = {
            "profile": ["unknown-profile", None, []],
            "layer": [0.21, "0.2", None],
            "scale": [0, 0.09, 3.01, True, "1", float("nan"), float("inf")],
            "infill": [-1, 101, 2.5, True, "15"],
            "supports": [1, "false"],
            "brim": [0, "true"],
            "extra": ["unexpected option"],
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(manager.SliceError) as error:
                        manager._settings({**self.settings, field: value})
                    self.assertTrue(400 <= error.exception.code < 500)

    def test_binary_stl_dimensions(self):
        self.assertEqual(tuple(manager._bounds(tetrahedron())), (12, 20, 8))

    def test_header_and_zero_normals(self):
        mesh = tetrahedron()
        ready = manager._prepare_stl(mesh)
        self.assertNotIn(b"test mesh", ready)
        self.assertEqual(struct.unpack_from("<3f", ready, 84), (0.0, 0.0, -1.0))
        for offset in range(84, len(mesh), 50):
            self.assertEqual(ready[offset+12:offset+50], mesh[offset+12:offset+50])

    def test_ascii_conversion(self):
        lines = ["solid unnamed"]
        for face in struct.iter_unpack("<12fH", tetrahedron()[84:]):
            lines.extend(["facet normal 0 0 0", "outer loop"])
            for i in (3, 6, 9):
                lines.append("vertex %f %f %f" % face[i:i+3])
            lines.extend(["endloop", "endfacet"])
        lines.append("endsolid unnamed")
        self.assertEqual(manager._bounds("\n".join(lines).encode()), (12, 20, 8))
        with self.assertRaises(manager.SliceError):
            manager._bounds("\n".join(lines[:-1]).encode())

    def test_busy_rejected(self):
        with manager._BUSY, self.assertRaises(manager.SliceError) as error:
            manager.slice_model(tetrahedron(), self.settings)
        self.assertEqual(error.exception.code, 409)

    def test_bad_meshes(self):
        valid = tetrahedron()
        for name, data in {
            "empty": b"",
            "missing triangles": bytes(84),
            "truncated": valid[:-1],
            "wrong count": valid[:80] + struct.pack("<I", 5) + valid[84:],
            "non-finite coordinate": tetrahedron(depth=float("nan")),
            "infinite coordinate": tetrahedron(height=float("inf")),
        }.items():
            with self.subTest(name=name), self.assertRaises(manager.SliceError):
                manager._bounds(data)

    @patch.object(manager, "_run")
    def test_oversize_after_scaling_never_reaches_worker(self, run):
        for axis in ("width", "depth", "height"):
            with self.subTest(axis=axis):
                mesh = tetrahedron(**{axis: self.profile[axis] * 0.75})
                with self.assertRaises(manager.SliceError) as error:
                    manager.slice_model(mesh, dict(self.settings, scale=2))
                self.assertTrue(400 <= error.exception.code < 500)
        run.assert_not_called()

    @patch.object(manager, "_run", return_value=b"G1 X1 Y2 E0.02\n")
    def test_valid_mesh_reaches_worker_once(self, run):
        mesh = tetrahedron()
        expected = manager._settings(self.settings)
        self.assertEqual(manager.slice_model(mesh, self.settings), run.return_value)
        run.assert_called_once_with(mesh, expected)


if __name__ == "__main__":
    unittest.main()

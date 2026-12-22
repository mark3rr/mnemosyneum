#!/usr/bin/env python3
"""Offline release checks for ADR-0130. Python standard library only.

Run python3 scripts/install/test-release.py <package.tar.gz> with the matching
SHA-256 file beside the archive. Never extract or execute the archived files.
"""
import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path, PurePosixPath


# Xcode also records the team outside the build settings.
SIGNING = re.compile(
    rb'^\s*(?:DEVELOPMENT_TEAM|DevelopmentTeam|PROVISIONING_PROFILE(?:_SPECIFIER)?)'
    rb'\s*[:=]\s*(?!\s*""\s*;?\s*$)\S', re.MULTILINE
)
LOCAL_FILES = {".mobileprovision", ".provisionprofile", ".p12", ".p8", ".key",
               ".pem", ".cer", ".pfx", ".xcuserstate"}
DASHBOARD = "services/system/mnemo-tools/dashboard/dashboard-custom"


def verify(package: Path) -> None:
    # Checksum verification alone cannot detect private metadata.
    expected = Path(str(package) + ".sha256").read_text().split()
    digest = hashlib.sha256()
    with package.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if expected != [digest.hexdigest(), package.name]:
        raise ValueError("Checksum or filename mismatch")

    dashboard = {}
    handoff = {}
    seen = set()
    empty_config = {f"config/mnemo/backup/{name}.json" for name in ("connections", "jobs", "settings")}
    root = None
    with tarfile.open(package, "r:gz") as archive:
        for item in archive:
            path = PurePosixPath(item.name)
            if not path.parts or path.is_absolute() or ".." in path.parts or path in seen:
                raise ValueError("Unsafe or duplicate archive path")
            seen.add(path)
            root = root or path.parts[0]
            if path.parts[0] != root or not (item.isfile() or item.isdir()):
                raise ValueError("Unexpected root, link or special file in archive")
            if item.uid or item.gid or item.uname or item.gname:
                raise ValueError("Local ownership metadata in archive")
            if item.isdir():
                continue
            name = path.relative_to(root).as_posix()
            if name in {"AGENTS.md", "CLAUDE.md", "developer-kit/SESSION.md",
                        "developer-kit/CONTEXT.md", "developer-kit/CONTEXT.example.md"}:
                handoff[name] = archive.extractfile(item).read()
            if name in {"config/mnemo/veroeffentlichung.json", "scripts/install/release-private.txt",
                        "scripts/install/release-scan-allow.txt"}:
                raise ValueError("Local configuration in package")
            if name in empty_config:
                if json.load(archive.extractfile(item)) != {}:
                    raise ValueError("Nonempty backup configuration")
                empty_config.remove(name)
            if name.startswith("apps/android/") and (
                    path.suffix.lower() in LOCAL_FILES | {".crt", ".jks", ".keystore"}
                    or path.name == "local.properties"):
                raise ValueError("Local Android file in package")
            if name.startswith("apps/apple/"):
                if path.suffix.lower() in LOCAL_FILES or "xcuserdata" in path.parts:
                    raise ValueError("Local Apple file in package")
                if path.name in {"project.yml", "project.yaml", "project.pbxproj"} or path.suffix == ".xcconfig":
                    if SIGNING.search(archive.extractfile(item).read()):
                        raise ValueError("Personal signing settings in Apple project")
            if name in {DASHBOARD + ".example.js", DASHBOARD + ".js"}:
                dashboard[name] = archive.extractfile(item).read()
    if (len(handoff) != 5 or not all(handoff.values()) or
            b"@AGENTS.md" not in handoff["CLAUDE.md"] or
            handoff["developer-kit/CONTEXT.md"] != handoff["developer-kit/CONTEXT.example.md"]):
        raise ValueError("Missing agent instructions or non-template project handoff")
    if empty_config:
        raise ValueError("Missing backup configuration template")
    if len(dashboard) != 2 or len(set(dashboard.values())) != 1:
        raise ValueError("Dashboard configuration missing or different from template")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    try:
        verify(parser.parse_args().package)
    except (OSError, ValueError, tarfile.TarError) as error:
        raise SystemExit(f"Package verification failed: {error}") from None
    print("OK: archive, checksum, ownership, backup templates, dashboard and Apple projects verified.")

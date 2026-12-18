"""Offline Command Center handoff tests. No system service or model is contacted."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]


class HandoffTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.jobs = self.root / "generated/mnemo-jobs"
        self.note = self.root / "developer-kit/CONTEXT.md"
        self.note.parent.mkdir()
        self.note.write_text("# Synthetic handoff\n")
        for path in ["scripts/mnemo", "scripts/agents/claude.sh", "scripts/agents/echo-agent.sh",
                     "scripts/agents/lokal.sh"]:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / path, target)
        config = self.root / "config/mnemo"
        config.mkdir(parents=True)
        (config / "deployment.yml").write_text('{"service_user":"test"}')
        agents = {
            "claude": {"adapter": "scripts/agents/claude.sh", "review": True},
            "echo": {"adapter": "scripts/agents/echo-agent.sh", "review": True},
            "lokal": {"adapter": "scripts/agents/lokal.sh"},
        }
        (config / "agent.yml").write_text(json.dumps({
            "active_agent": "claude", "autonomy_mode": "autonomous", "agents": agents,
        }))
        # The synthetic config is JSON, a YAML subset. Keep this test dependency-free.
        (self.root / "yaml.py").write_text("from json import load as safe_load\n")
        (self.root / "generated/reports").mkdir(parents=True)
        self.stub("systemd-run", "exit 0")
        self.stub("sleep", "exit 0")
        self.stub("scripts/wiki-publish.py", "touch published")
        self.stub("claude", 'printf "%s\\n" "$@" > arguments\n'
                  'case "$REPLY_KIND" in fail) exit 3 ;; empty) exit 0 ;; esac\n'
                  'echo "Synthetic report"')
        self.env = dict(PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                        HOME=str(self.root), PYTHONPATH=str(self.root),
                        GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
        self.cmd("git", "init", "-q")
        self.commit_note()

    def stub(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def cmd(self, *args, ok=True, **env):
        result = subprocess.run(args, cwd=self.root, env={**self.env, **env},
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout.strip()

    def commit_note(self):
        self.cmd("git", "add", "--", "developer-kit/CONTEXT.md")
        self.cmd("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "Synthetic change")

    def queue(self, *args, **env):
        previous = set(self.jobs.glob("*"))
        self.cmd("scripts/mnemo", *args, **env)
        job, = set(self.jobs.glob("*")) - previous
        return job

    def execute(self, job, reply="ok"):
        self.cmd("scripts/mnemo", "_run-job", job.name, REPLY_KIND=reply)
        return json.loads((job / "status.json").read_text())["status"]

    def test_local_handoff_and_uncommitted_warning(self):
        self.assertIn("Synthetic handoff", self.cmd("scripts/mnemo", "handoff"))
        self.note.write_text("Updated")
        self.assertIn("not shared", self.cmd("scripts/mnemo", "handoff"))
        self.assertFalse(self.jobs.exists())
        self.note.unlink()
        self.note.symlink_to("missing")
        self.cmd("scripts/mnemo", "handoff", ok=False)

    def test_instruction_chain_and_template(self):
        bridge = (REPO / "CLAUDE.md").read_text()
        self.assertIn("@AGENTS.md", bridge)
        self.assertIn("@developer-kit/SESSION.md", bridge)
        for path in ("AGENTS.md", "CLAUDE.md", "developer-kit/SESSION.md"):
            self.assertIn("CONTEXT.md", (REPO / path).read_text())
        self.assertTrue((REPO / "developer-kit/CONTEXT.example.md").is_file())
        self.note.parent.rename(self.root / "elsewhere")
        (self.root / "developer-kit").symlink_to("elsewhere")
        self.cmd("scripts/mnemo", "handoff", ok=False)

    def test_review_support_is_checked_again_at_dispatch(self):
        job = self.queue("review", "HEAD")
        config = self.root / "config/mnemo/agent.yml"
        data = json.loads(config.read_text())
        del data["agents"]["claude"]["review"]
        config.write_text(json.dumps(data))
        self.cmd("scripts/mnemo", "_run-job", job.name, ok=False)
        self.assertEqual(json.loads((job / "status.json").read_text())["status"], "FAILED")
        self.assertFalse((self.root / "arguments").exists())

    def test_review_pins_commit_and_skips_publication(self):
        revision = self.cmd("git", "rev-parse", "HEAD")
        job = self.queue("review", "HEAD")
        self.note.write_text("Next task")
        self.commit_note()
        brief = (job / "brief.md").read_text()
        self.assertIn(revision, brief)
        self.assertNotIn(self.cmd("git", "rev-parse", "HEAD"), brief)
        self.assertIn("supervised", brief)
        self.assertIn("Independent review", brief)
        self.assertNotIn("IMPLEMENTIERUNG", brief)
        self.assertEqual(self.execute(job), "FINISHED")
        args = (self.root / "arguments").read_text().splitlines()
        self.assertEqual(args[args.index("--permission-mode") + 1], "plan")
        self.assertNotIn("bypassPermissions", args)
        self.assertNotIn("acceptEdits", args)
        self.assertIn("--strict-mcp-config", args)
        self.assertEqual((job / "report.md").read_text().strip(), "Synthetic report")
        self.assertEqual((job / "phase").read_text().strip(), "ABSCHLUSS")
        self.assertFalse((self.root / "published").exists())

    def test_unavailable_revision_never_queues(self):
        for args in [("--help",), ("HEAD", "extra"), ("0" * 40,), ("HEAD~1",)]:
            self.cmd("scripts/mnemo", "review", *args, ok=False)
        self.assertFalse(list(self.jobs.iterdir()))

    def test_incomplete_review_fails(self):
        for reply in ("empty", "fail"):
            job = self.queue("review")
            self.assertEqual(self.execute(job, reply), "FAILED")
        self.assertFalse((self.root / "published").exists())

    def test_review_never_runs_demo_commit_or_workshop(self):
        before = self.cmd("git", "rev-parse", "HEAD")
        echo = self.queue("review", before[:10], MNEMO_AGENT="echo")
        self.assertEqual(self.execute(echo), "FINISHED")
        self.assertIn("No independent", (echo / "report.md").read_text())
        self.cmd("scripts/mnemo", "review", MNEMO_AGENT="lokal", ok=False)
        self.assertEqual(list(self.jobs.iterdir()), [echo])
        self.assertEqual(self.cmd("git", "rev-parse", "HEAD"), before)
        self.assertFalse((self.root / "published").exists())

    def test_implementation_keeps_workflow(self):
        title = base64.b64encode(b"Test").decode()
        for kind in ("Task", "Sprint"):
            job = self.queue("_api-start-job", kind, title, "", "", "supervised", "1")
            brief = (job / "brief.md").read_text()
            for item in ("AGENTS.md", "developer-kit/SESSION.md", "developer-kit/CONTEXT.md",
                         "IMPLEMENTIERUNG", "ABSCHLUSS"):
                self.assertIn(item, brief)
            self.assertNotIn("Independent review", brief)
        self.assertEqual(self.execute(job), "FINISHED")
        self.assertIn("acceptEdits", (self.root / "arguments").read_text())
        self.assertTrue((self.root / "published").exists())


if __name__ == "__main__":
    unittest.main()

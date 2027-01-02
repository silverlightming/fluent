"""Offline tests. All remotes used by the tests are temporary local repositories."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import handoff as h


class Transfer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.folder = self.base / "sample"
        self.folder.mkdir()
        self.csv = self.folder / "metrics.csv"
        self.md = self.folder / "summary.md"
        self.md.write_text("# F001\nSynthetic sample for offline tests only.", encoding="utf-8")
        self.rows = [",".join(h.FIELDS)]
        for model in ("rebound", "reversible"):
            for age in (30, 40):
                self.rows.append(f"net_exit,{model},5,first_turn,{age},pct,1,2,1,observed")
            self.rows.append(f"residence_end,{model},5,first_turn,40,ms,1,0.8,-0.2,observed")
        self.csv.write_bytes(("\r\n".join(self.rows) + "\r\n").encode("utf-8-sig"))

    def test_csv_normalized(self):
        exported = h.checked(self.folder, "F001")
        self.assertEqual(exported["metrics.csv"].decode(), "\n".join(self.rows) + "\n")

    def test_reject_invalid_metrics(self):
        for row in [self.rows[1], self.rows[1].replace("1,2,1", "1,2,-1"),
                    self.rows[1].replace("1,2,1", "1,NaN,1"), self.rows[1].replace("observed", "unavailable")]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.csv.write_text("\n".join(self.rows + [row] if row == self.rows[1] else [self.rows[0], row, *self.rows[2:]]))
                h.checked(self.folder, "F001")
        self.csv.write_text("\n".join(self.rows[:-1]))
        with self.assertRaises(ValueError):
            h.checked(self.folder, "F001")

    def test_privacy_and_scope(self):
        for content in (r"F001 Result in D:\work\project\raw", "F001 see https://example.org/records",
                        "F001 contact staff@example.org", "F002 This is a different task."):
            self.md.write_text(content)
            with self.assertRaises(ValueError):
                h.checked(self.folder, "F001")
        self.md.write_text("F001 synthetic summary for test only")
        (self.folder / "raw.dat.h5").write_text("test")
        with self.assertRaises(ValueError):
            h.checked(self.folder, "F001")

    def test_f011_return_scope(self):
        root = self.base
        (root/"tasks").mkdir()
        (root/"status").mkdir()
        (root/"CURRENT").write_text("F012")
        (root/"tasks/F012.md").write_text("F012 test")
        shutil.copyfile(h.ROOT/"tasks/F011.md", root/"tasks/F011.md")
        for task in ("F010", "F011", "F012"):
            h.dump(root/f"status/{task}.json", {"task":task, "state":"pending"})
        h.require_pending(root, "F011")
        h.require_pending(root, "F012")
        with self.assertRaises(ValueError):
            h.require_pending(root, "F010")
        (root/"tasks/F011.md").write_text("changed")
        with self.assertRaises(ValueError):
            h.require_pending(root, "F011")
        h.require_pending(root, "F012")

    def test_parallel_returns(self):
        local = self.base / "dedicated"
        remote = self.base / "remote.git"
        local.mkdir()
        for name in (".gitignore", ".gitattributes", "tasks/F011.md"):
            (local / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(h.ROOT / name, local / name)
        (local / "tasks/F012.md").write_text("F012 test")
        (local / "CURRENT").write_text("F012")
        (local / "status").mkdir()
        for code in ("F011", "F012"):
            h.dump(local / f"status/{code}.json", {"task":code, "state":"pending"})
        env = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "example@example.invalid",
               "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "example@example.invalid"}
        with patch.dict(os.environ, env), patch.object(h, "ROOT", local), patch.object(h, "REMOTE", remote.as_uri()):
            h.git(local, "init", "-q", "-b", "main")
            h.git(local, "add", "--", "CURRENT", "tasks", "status", ".gitignore", ".gitattributes")
            h.git(local, "commit", "-qm", "Tasks")
            h.git(self.base, "clone", "-q", "--bare", str(local), str(remote))
            for code in ("F011", "F012"):
                self.md.write_text(code + " synthetic, independent result")
                with patch("sys.argv", ["handoff.py", "publish", code, str(self.folder), "--reviewed"]):
                    h.main()
                h.git(local, "pull", "--ff-only", "-q", str(remote), "main")
                self.assertEqual(h.current(local), "F012")
                h.verify(local, code)
                if code == "F011":
                    self.assertEqual(h.state(local, "F012"), "pending")
                with self.assertRaises(ValueError):
                    h.require_pending(local, code)
            h.verify(local, "F011")

    def test_round_trip(self):
        local = self.base / "dedicated"
        remote = self.base / "remote.git"
        local.mkdir()
        for name in (".gitignore", ".gitattributes", "tasks/F001.md"):
            (local / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(h.ROOT / name, local / name)
        (local / "CURRENT").write_text("F001\n", encoding="utf-8")
        (local / "status").mkdir()
        h.dump(local / "status/F001.json", {"task":"F001", "state":"pending"})
        env = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "example@example.invalid",
               "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "example@example.invalid"}
        with patch.dict(os.environ, env), patch.object(h, "ROOT", local), patch.object(h, "REMOTE", remote.as_uri()):
            h.git(local, "init", "-q", "-b", "main")
            h.git(local, "add", "--", "CURRENT", "tasks/F001.md", "status/F001.json", ".gitignore", ".gitattributes")
            h.git(local, "commit", "-qm", "Task")
            h.git(self.base, "clone", "-q", "--bare", str(local), str(remote))
            data = h.checked(self.folder, "F001")
            h.publish("F001", data)
            with self.assertRaises(ValueError):
                h.publish("F001", data)
            h.git(local, "pull", "--ff-only", "-q", str(remote), "main")
            self.assertEqual(h.verify(local, "F001")["files"], h.inventory(data))
            self.assertEqual(len(h.git(local, "diff", "--name-only", "HEAD~1", "HEAD").splitlines()), 4)
            with self.assertRaises(ValueError):
                h.publish("F001", data)
            (local / "results/F001/summary.md").write_text("F001 the result has been altered")
            with self.assertRaises(ValueError):
                h.verify(local, "F001")


if __name__ == "__main__":
    unittest.main()

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import releases


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "repo"
        self.remote = self.base / "remote.git"
        self.root.mkdir()
        subprocess.run(["git", "init", "--bare", str(self.remote)], check=True, capture_output=True)
        self.git("init", "-b", "main")
        self.git("remote", "add", "origin", str(self.remote))
        (self.root / "VERSION").write_text("0.4.0\n")
        (self.root / "app.py").write_text("value = 1\n")
        self.git("add", ".")
        self.commit("Base")
        self.git("push", "origin", "main")
        self.git("tag", "v0.4.0")
        self.git("push", "origin", "v0.4.0")
        self.releases = self.base / "releases"
        self.patch = patch.object(releases, "OFFICIAL_REMOTES", frozenset({str(self.remote)}))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@localhost", *args], stderr=subprocess.PIPE, text=True).strip()

    def commit(self, message):
        self.git("commit", "-m", message)

    def test_sync_verifies_github_without_moving_local_main(self):
        before = self.git("rev-parse", "main")
        manifest = releases.sync(self.root, self.releases, "0.4.0")
        self.assertEqual(manifest["commit"], before)
        self.assertEqual(self.git("rev-parse", "main"), before)
        path = self.releases / before / "manifest.json"
        releases.verify(path, self.root)
        releases.verify_remote(manifest, self.root)
        self.assertEqual(len(releases.installed(self.releases, self.root)), 1)

    def test_rejects_tag_outside_main_and_wrong_version(self):
        self.git("switch", "-c", "feature")
        (self.root / "app.py").write_text("value = 2\n")
        self.git("add", ".")
        self.commit("Cambio")
        self.git("tag", "v0.5.0")
        self.git("push", "origin", "v0.5.0")
        with self.assertRaises(ValueError):
            releases.sync(self.root, self.releases, "0.5.0")
        self.git("tag", "v0.6.0", "main")
        self.git("push", "origin", "v0.6.0")
        with self.assertRaises(ValueError):
            releases.sync(self.root, self.releases, "0.6.0")

    def test_rejects_tag_on_merged_side_branch(self):
        self.git("switch", "-c", "feature")
        (self.root / "VERSION").write_text("0.5.0\n")
        (self.root / "app.py").write_text("value = 2\n")
        self.git("add", ".")
        self.commit("Cambio lateral")
        self.git("tag", "v0.5.0")
        self.git("switch", "main")
        self.git("merge", "--no-ff", "feature", "-m", "Integrar")
        self.git("push", "origin", "main", "v0.5.0")
        with self.assertRaises(ValueError):
            releases.sync(self.root, self.releases, "0.5.0")

    def test_detects_modified_source_even_if_manifest_is_edited(self):
        manifest = releases.sync(self.root, self.releases, "0.4.0")
        path = self.releases / manifest["commit"] / "manifest.json"
        data = b"value = 99\n"
        (path.parent / "source/app.py").write_bytes(data)
        manifest["files"]["app.py"] = hashlib.sha256(data).hexdigest()
        path.write_text(json.dumps(manifest))
        with self.assertRaises(ValueError):
            releases.verify(path, self.root)

    def test_rejects_moved_remote_tag(self):
        manifest = releases.sync(self.root, self.releases, "0.4.0")
        (self.root / "app.py").write_text("value = 2\n")
        self.git("add", ".")
        self.commit("Cambio")
        self.git("push", "origin", "main")
        self.git("tag", "-f", "v0.4.0")
        self.git("push", "--force", "origin", "v0.4.0")
        with self.assertRaises(ValueError):
            releases.verify_remote(manifest, self.root)

    def test_rejects_unofficial_remote_and_invalid_version(self):
        with self.assertRaises(ValueError):
            releases.sync(self.root, self.releases, "../main")
        self.git("remote", "set-url", "origin", str(self.base / "other.git"))
        with self.assertRaises(ValueError):
            releases.sync(self.root, self.releases, "0.4.0")


if __name__ == "__main__":
    unittest.main()

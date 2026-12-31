import subprocess
import tempfile
import unittest
from pathlib import Path

from app import releases


class ReleaseTests(unittest.TestCase):
    def test_publication_requires_clean_commit_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            (root / "app").mkdir()
            (root / "app/server.py").write_text("# aplicación\n", encoding="utf-8")
            (root / "VERSION").write_text("0.3.0\n", encoding="utf-8")
            (root / "constituyentes.js").write_text("const constituents = {};\n", encoding="utf-8")
            def git(*args):
                subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
            git("init", "-b", "main")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-m", "Base")
            git("switch", "-c", "feature")
            (root / "app/server.py").write_text("# revisión\n", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@localhost", "commit", "-m", "Cambio")
            startup = releases.source_state(root)
            directory = Path(temporary) / "releases"
            approval = dict(reviewer="Test", comment="Prueba", confirmed=True)
            with self.assertRaises(ValueError):
                releases.publish(root, directory, startup, dict(approval, confirmed=False))
            manifest = releases.publish(root, directory, startup, approval)
            self.assertEqual(releases.git(root, "rev-parse", "main"), manifest["commit"])
            self.assertEqual(releases.git(root, "rev-parse", "v0.3.0^{}"), manifest["commit"])
            path = directory / manifest["commit"] / "manifest.json"
            _, snapshot = releases.verify(path)
            (snapshot / "app/server.py").write_text("cambio", encoding="utf-8")
            with self.assertRaises(ValueError):
                releases.verify(path)


if __name__ == "__main__":
    unittest.main()

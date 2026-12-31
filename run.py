"""Entrada local para desarrollo y publicaciones aprobadas."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

from app import releases

ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT / "datos/privados"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("development", "production"))
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    if args.mode == "development":
        command = [sys.executable, "-m", "app.server", "--mode", "development",
                   "--port", str(args.port or 8766)]
        return subprocess.call(command, cwd=ROOT)
    manifests = []
    for path in (PRIVATE / "releases").glob("*/manifest.json"):
        manifest, snapshot = releases.verify(path)
        manifests.append((manifest, snapshot, path))
    if not manifests:
        parser.error("No hay una versión aprobada. Inicia development y aprueba una versión.")
    manifest, snapshot, path = max(manifests, key=lambda item: item[0]["date"])
    command = [sys.executable, "-m", "app.server", "--mode", "production",
               "--port", str(args.port or 8765), "--release-manifest", str(path),
               "--database", str(PRIVATE / "produccion.sqlite3"),
               "--governance", str(PRIVATE / "seguimiento.sqlite3")]
    print(f"Producción v{manifest['version']} · {manifest['commit'][:12]}", flush=True)
    return subprocess.call(command, cwd=snapshot, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


if __name__ == "__main__":
    raise SystemExit(main())

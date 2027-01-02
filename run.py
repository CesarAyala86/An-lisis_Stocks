"""Entrada local para desarrollo y versiones publicadas en GitHub."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

from app import releases

ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT / "datos/privados"
RELEASES = PRIVATE / "releases"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("development", "production", "sync"))
    parser.add_argument("version", nargs="?")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    if args.mode == "sync":
        if not args.version:
            parser.error("Indica la versión, por ejemplo 0.4.0")
        try:
            manifest = releases.sync(ROOT, RELEASES, args.version)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            parser.error(str(error))
        print(f"Instalada {manifest['tag']} · {manifest['commit'][:12]}")
        return 0
    if args.mode == "development":
        if args.version:
            parser.error("Desarrollo no acepta una versión")
        command = [sys.executable, "-m", "app.server", "--mode", "development",
                   "--port", str(args.port or 8766)]
        os.chdir(ROOT)
        os.execve(sys.executable, command, os.environ.copy())
    try:
        manifests = releases.installed(RELEASES, ROOT)
        if not manifests:
            parser.error("No hay versiones instaladas desde GitHub. Ejecuta run.py sync VERSION.")
        if args.version:
            releases.version_tag(args.version)
            manifests = [(m, p) for m, p in manifests if m["version"] == args.version]
            if not manifests:
                parser.error("La versión solicitada no está instalada")
        manifest, path = manifests[0]
        releases.verify_remote(manifest, ROOT)
        _, snapshot = releases.verify(path, ROOT)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.error(f"No se pudo verificar la versión de GitHub: {error}")
    command = [sys.executable, "-m", "app.server", "--mode", "production",
               "--port", str(args.port or 8765), "--release-manifest", str(path),
               "--release-repository", str(ROOT),
               "--database", str(PRIVATE / "produccion.sqlite3"),
               "--governance", str(PRIVATE / "seguimiento.sqlite3")]
    print(f"Producción v{manifest['version']} · {manifest['commit'][:12]}", flush=True)
    os.chdir(snapshot)
    os.execve(sys.executable, command, {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


if __name__ == "__main__":
    raise SystemExit(main())

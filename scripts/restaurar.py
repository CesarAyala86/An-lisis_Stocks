"""Crea una copia verificada de un respaldo SQLite en un destino nuevo."""
import argparse
import os
import sqlite3
from pathlib import Path


def restore(source, destination):
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    if not source.is_file():
        raise ValueError("El respaldo no existe")
    with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as original:
        if original.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("El respaldo no supera la verificación de integridad")
        if original.execute("PRAGMA user_version").fetchone()[0] not in (1, 2):
            raise ValueError("Versión de base de datos no compatible")
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        try:
            with sqlite3.connect(destination) as copy:
                original.backup(copy)
        except Exception:
            destination.unlink()
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("respaldo", type=Path)
    parser.add_argument("destino_nuevo", type=Path)
    args = parser.parse_args()
    restore(args.respaldo, args.destino_nuevo)
    print("Copia verificada creada en", args.destino_nuevo)

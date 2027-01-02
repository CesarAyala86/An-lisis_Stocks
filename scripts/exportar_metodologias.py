"""Exporta metodologías aprobadas para revisión y versionamiento en Git."""
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "datos/privados/seguimiento.sqlite3"


def export():
    if not DATABASE.is_file():
        raise SystemExit("No existe la base de desarrollo")
    with sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute("""
            SELECT m.*, a.reviewer, a.date AS approved_at, a.comment
            FROM methods m JOIN method_approvals a ON a.method_id = m.id
            ORDER BY m.name, m.revision
        """).fetchall()
    for row in rows:
        record = dict(row)
        target = ROOT / "metodologias" / record["name"] / f"rev-{record['revision']:03d}.json"
        content = json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_text(encoding="utf-8") != content:
                raise ValueError(f"La revisión existente difiere: {target}")
        else:
            with target.open("x", encoding="utf-8") as output:
                output.write(content)
    print(f"{len(rows)} metodologías aprobadas exportadas para revisión en Git")


if __name__ == "__main__":
    export()

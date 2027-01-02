"""Valida fichas de investigación sin modificar los datos."""
import argparse
import json
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATES = {"propuesta", "en revisión", "aprobada", "rechazada"}
TEXT_FIELDS = (
    "id", "titulo", "autor", "codigo_commit", "metodologia", "hipotesis",
    "resultados", "limitaciones", "motivo_cambio",
)


def validate(path, check_git=False):
    errors = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [str(error)]
    if not isinstance(data, dict):
        return ["La ficha debe ser un objeto JSON"]
    for field in TEXT_FIELDS:
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append(f"Campo de texto requerido: {field}")
    for field in ("fecha", "fecha_corte"):
        try:
            date.fromisoformat(data.get(field, ""))
        except (TypeError, ValueError):
            errors.append(f"Fecha inválida: {field}")
    revision = data.get("revision")
    if type(revision) is not int or revision < 1:
        errors.append("revision debe ser un entero positivo")
    elif path.name != f"rev-{revision:03d}.json":
        errors.append("El nombre del archivo no coincide con revision")
    elif revision > 1:
        previous = f"rev-{revision - 1:03d}.json"
        if data.get("revision_anterior") != previous or not (path.parent / previous).is_file():
            errors.append("Falta la referencia o el archivo de la revisión anterior")
        else:
            try:
                prior = json.loads((path.parent / previous).read_text(encoding="utf-8"))
                if prior.get("id") != data.get("id") or prior.get("revision") != revision - 1:
                    errors.append("La revisión anterior pertenece a otro estudio o tiene otra secuencia")
            except (OSError, ValueError, AttributeError):
                errors.append("La revisión anterior es inválida")
    elif data.get("revision_anterior") is not None:
        errors.append("La primera revisión no debe tener revisión anterior")
    if not isinstance(data.get("estado"), str) or data["estado"] not in STATES:
        errors.append("Estado inválido")
    if not isinstance(data.get("fuentes"), list) or not isinstance(data.get("parametros"), dict):
        errors.append("fuentes debe ser lista y parametros debe ser objeto")
    if data.get("estado") == "aprobada":
        approval = data.get("aprobacion")
        if not isinstance(approval, dict) or not all(
            isinstance(approval.get(key), str) and approval[key].strip()
            for key in ("responsable", "fecha", "referencia")
        ):
            errors.append("La aprobación requiere responsable, fecha y referencia")
        else:
            try:
                date.fromisoformat(approval["fecha"])
            except ValueError:
                errors.append("Fecha de aprobación inválida")
            reference = Path(approval["referencia"])
            target = (ROOT / reference).resolve()
            approvals = (ROOT / "docs/aprobaciones").resolve()
            if reference.is_absolute() or approvals not in target.parents or not target.is_file():
                errors.append("La referencia debe apuntar a un registro de aprobación del repositorio")
            else:
                text = target.read_text(encoding="utf-8")
                if not all(str(value) in text for value in
                           (data.get("id"), data.get("codigo_commit"), approval["responsable"])):
                    errors.append("El registro de aprobación debe identificar estudio, commit y responsable")
        commit = data.get("codigo_commit", "")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            errors.append("Una ficha aprobada requiere el hash completo del commit")
        elif check_git:
            result = subprocess.run(
                ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
                cwd=ROOT, capture_output=True, check=False,
            )
            if result.returncode:
                errors.append("El commit indicado no existe en este repositorio")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="Verificar commits de fichas aprobadas")
    args = parser.parse_args()
    files = sorted((ROOT / "analisis").rglob("rev-*.json"))
    count = 0
    for path in files:
        for error in validate(path, args.git):
            print(f"{path.relative_to(ROOT)} — {error}")
            count += 1
    print(f"{len(files)} revisiones verificadas, {count} errores")
    return int(count > 0)


if __name__ == "__main__":
    raise SystemExit(main())

"""Capítulos independientes de investigación y referencias entre revisiones."""
import json
import re
import uuid
from datetime import date

from . import db, instruments

CHAPTERS = {
    "valoracion": "Valoración fundamental",
    "mercado": "Precio y comportamiento de mercado",
    "noticias": "Noticias y contexto",
    "evaluacion": "Evaluación final",
}


def create(connection, payload, legacy_id=None, require_method=False):
    ticker = str(payload.get("ticker", "")).strip().upper()
    if not legacy_id and instruments.canonical(ticker) in instruments.FUNDS:
        raise ValueError("Los fondos y trusts se siguen en el portafolio y no admiten valoración de acciones")
    chapter = payload.get("chapter")
    if not ticker or chapter not in CHAPTERS:
        raise ValueError("Ticker o capítulo inválido")
    series = str(payload.get("series") or "principal").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", series):
        raise ValueError("Identificador de estudio inválido. Usa letras sin tilde, números, guion o guion bajo")
    cutoff = payload.get("cutoff", "")
    date.fromisoformat(cutoff)
    title = str(payload.get("title", "")).strip()
    notes = str(payload.get("notes", "")).strip()
    if not title or not notes:
        raise ValueError("Título y contenido son obligatorios")
    references = payload.get("references", [])
    if not isinstance(references, list) or not all(isinstance(r, str) for r in references):
        raise ValueError("Referencias inválidas")
    for reference in references:
        row = connection.execute("SELECT ticker FROM studies WHERE id = ?", (reference,)).fetchone()
        if row is None or row["ticker"] != ticker:
            raise ValueError("Las referencias deben pertenecer a la misma acción")
    method_id = payload.get("method_id") or None
    if require_method and not method_id:
        raise ValueError("Selecciona una metodología aprobada")
    if method_id:
        method = connection.execute("""
            SELECT m.id, a.method_id AS approved FROM methods m
            LEFT JOIN method_approvals a ON a.method_id = m.id WHERE m.id = ?
        """, (method_id,)).fetchone()
        if not method or (require_method and not method["approved"]):
            raise ValueError("Metodología inexistente o pendiente de aprobación")
    if chapter == "evaluacion" and not legacy_id:
        chapters = {connection.execute("SELECT chapter FROM studies WHERE id = ?", (ref,)).fetchone()[0]
                    for ref in references}
        if not {"valoracion", "mercado", "noticias"}.issubset(chapters):
            raise ValueError("La evaluación requiere referencias de valoración, mercado y noticias")
    previous = connection.execute(
        "SELECT id, revision FROM studies WHERE ticker = ? AND chapter = ? AND series = ? ORDER BY revision DESC LIMIT 1",
        (ticker, chapter, series),
    ).fetchone()
    revision = previous["revision"] + 1 if previous else 1
    content = {
        "title": title, "cutoff": cutoff, "notes": notes,
        "method": str(payload.get("method", "")).strip(),
        "sources": str(payload.get("sources", "")).strip(),
        "references": references, "previous": previous["id"] if previous else None,
        "code_version": str(payload.get("code_version", "")).strip(),
        "method_id": method_id,
    }
    for field in ("market_price", "target_price"):
        value = payload.get(field)
        if value not in (None, ""):
            from .portfolio import positive
            content[field] = str(positive(value, field))
    if legacy_id:
        content["legacy_record"] = payload.get("legacy_record")
    identifier = legacy_id or str(uuid.uuid4())
    connection.execute("INSERT INTO studies VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (identifier, ticker, chapter, series, revision, db.timestamp(),
                        json.dumps(content, ensure_ascii=False)))
    db.event(connection, "study.created", identifier)
    return identifier


def approve(connection, identifier, payload):
    reviewer = str(payload.get("reviewer", "")).strip()
    comment = str(payload.get("comment", "")).strip()
    if not reviewer or not comment or payload.get("confirmed") is not True:
        raise ValueError("Confirma la aprobación e indica responsable y comentario")
    study = connection.execute("SELECT chapter, content FROM studies WHERE id = ?", (identifier,)).fetchone()
    if not study:
        raise ValueError("La revisión no existe")
    content = json.loads(study["content"])
    if not content.get("sources"):
        raise ValueError("La revisión requiere fuentes documentadas")
    method = connection.execute("SELECT 1 FROM method_approvals WHERE method_id = ?",
                                (content.get("method_id"),)).fetchone()
    if not method:
        raise ValueError("La revisión requiere una metodología aprobada")
    if not re.fullmatch(r"[0-9a-f]{40}", content.get("code_version", "")):
        raise ValueError("La revisión requiere un commit completo de código")
    if study["chapter"] == "evaluacion":
        for reference in content.get("references", []):
            referenced = connection.execute("""
                SELECT s.content FROM studies s JOIN approvals a ON a.study_id = s.id WHERE s.id = ?
            """, (reference,)).fetchone()
            if not referenced:
                raise ValueError("Las revisiones referenciadas deben estar aprobadas")
            reference_content = json.loads(referenced["content"])
            if not connection.execute("SELECT 1 FROM method_approvals WHERE method_id = ?",
                                      (reference_content.get("method_id"),)).fetchone():
                raise ValueError("Las referencias históricas requieren una revisión con metodología aprobada")
    if connection.execute("SELECT 1 FROM approvals WHERE study_id = ?", (identifier,)).fetchone():
        raise ValueError("La revisión ya está aprobada")
    connection.execute("INSERT INTO approvals VALUES (?, ?, ?, ?)",
                       (identifier, reviewer, db.timestamp(), comment))
    db.event(connection, "study.approved", identifier)


def create_method(connection, payload, commit):
    name = str(payload.get("name") or "").strip().lower()
    description = str(payload.get("description") or "").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", name) or not description:
        raise ValueError("Indica identificador y descripción de la metodología")
    if not commit or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Se requiere un commit de código válido")
    revision = connection.execute("SELECT COALESCE(MAX(revision), 0) + 1 FROM methods WHERE name = ?",
                                  (name,)).fetchone()[0]
    identifier = str(uuid.uuid4())
    connection.execute("INSERT INTO methods VALUES (?, ?, ?, ?, ?, ?)",
                       (identifier, name, revision, description, commit, db.timestamp()))
    db.event(connection, "method.created", identifier)
    return identifier


def approve_method(connection, identifier, payload):
    reviewer = str(payload.get("reviewer") or "").strip()
    comment = str(payload.get("comment") or "").strip()
    if not reviewer or not comment or payload.get("confirmed") is not True:
        raise ValueError("Confirma responsable y motivo de aprobación")
    if not connection.execute("SELECT 1 FROM methods WHERE id = ?", (identifier,)).fetchone():
        raise ValueError("Metodología inexistente")
    connection.execute("INSERT INTO method_approvals VALUES (?, ?, ?, ?)",
                       (identifier, reviewer, db.timestamp(), comment))
    db.event(connection, "method.approved", identifier)

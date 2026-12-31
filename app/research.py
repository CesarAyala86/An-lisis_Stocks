"""Capítulos independientes de investigación y referencias entre revisiones."""
import json
import re
import uuid
from datetime import date

from . import db

CHAPTERS = {
    "valoracion": "Valoración fundamental",
    "mercado": "Precio y comportamiento de mercado",
    "noticias": "Noticias y contexto",
    "evaluacion": "Evaluación final",
}


def create(connection, payload, legacy_id=None):
    ticker = str(payload.get("ticker", "")).strip().upper()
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
    if not connection.execute("SELECT 1 FROM studies WHERE id = ?", (identifier,)).fetchone():
        raise ValueError("La revisión no existe")
    if connection.execute("SELECT 1 FROM approvals WHERE study_id = ?", (identifier,)).fetchone():
        raise ValueError("La revisión ya está aprobada")
    connection.execute("INSERT INTO approvals VALUES (?, ?, ?, ?)",
                       (identifier, reviewer, db.timestamp(), comment))
    db.event(connection, "study.approved", identifier)

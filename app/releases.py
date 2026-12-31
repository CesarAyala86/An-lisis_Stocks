"""Publicaciones locales inmutables a partir de commits limpios de Git."""
import hashlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from . import db


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def source_state(root):
    try:
        return {"commit": git(root, "rev-parse", "HEAD"),
                "clean": not git(root, "status", "--porcelain", "--untracked-files=normal")}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "clean": False}


def hashes(root):
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*"))
            if path.is_file() and "__pycache__" not in path.parts}


def verify(manifest_path):
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not all(manifest.get(key) for key in ("commit", "version", "reviewer", "date", "comment", "files")):
        raise ValueError("Publicación sin aprobación completa")
    snapshot = manifest_path.parent / "source"
    if hashes(snapshot) != manifest["files"]:
        raise ValueError("La publicación fue modificada o está incompleta")
    if (snapshot / "VERSION").read_text().strip() != manifest["version"]:
        raise ValueError("Versión de publicación inconsistente")
    return manifest, snapshot


def publish(root, release_dir, startup, payload):
    release_dir = Path(release_dir)
    release_dir.mkdir(parents=True, exist_ok=True)
    with (release_dir / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _publish(root, release_dir, startup, payload)


def _publish(root, release_dir, startup, payload):
    reviewer = str(payload.get("reviewer") or "").strip()
    comment = str(payload.get("comment") or "").strip()
    if not reviewer or not comment or payload.get("confirmed") is not True:
        raise ValueError("Se requiere confirmación explícita, responsable y motivo")
    current = source_state(root)
    if not startup["clean"] or not current["clean"] or current["commit"] != startup["commit"]:
        raise ValueError("Confirma un commit limpio y reinicia desarrollo antes de aprobar")
    commit = current["commit"]
    main = git(root, "rev-parse", "refs/heads/main")
    subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", main, commit],
                   check=True, capture_output=True)
    worktrees = git(root, "worktree", "list", "--porcelain")
    if main != commit and "branch refs/heads/main" in worktrees:
        raise ValueError("main está activa en otro árbol de trabajo")
    version = (Path(root) / "VERSION").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Versión inválida")
    release_dir = Path(release_dir)
    release_dir.mkdir(parents=True, exist_ok=True)
    for existing in release_dir.glob("*/manifest.json"):
        manifest, _ = verify(existing)
        if manifest["version"] == version:
            if manifest["commit"] == commit:
                return manifest
            raise ValueError("Esta versión ya fue publicada. Incrementa VERSION antes de aprobar otro código.")
    destination = release_dir / commit
    with tempfile.TemporaryDirectory(dir=release_dir) as temporary:
        temporary = Path(temporary)
        archive = temporary / "source.tar"
        with archive.open("wb") as output:
            subprocess.run(["git", "-C", str(root), "archive", commit], stdout=output, check=True)
        snapshot = temporary / "release" / "source"
        snapshot.mkdir(parents=True)
        with tarfile.open(archive) as source:
            for member in source.getmembers():
                path = Path(member.name)
                if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
                    raise ValueError("Archivo de publicación inválido")
                if member.isfile():
                    target = snapshot / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.extractfile(member) as input_file, target.open("wb") as output_file:
                        shutil.copyfileobj(input_file, output_file)
        manifest = {"commit": commit, "version": version, "reviewer": reviewer,
                    "comment": comment, "date": db.timestamp(), "files": hashes(snapshot)}
        (temporary / "release" / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        tag = "v" + version
        subprocess.run(["git", "-C", str(root), "-c", "user.name=Codex",
                        "-c", "user.email=codex@localhost", "tag", "-a", tag, commit,
                        "-m", f"Aprobado por {reviewer}: {comment}"], check=True)
        try:
            if main != commit:
                subprocess.run(["git", "-C", str(root), "update-ref", "refs/heads/main", commit, main], check=True)
            os.replace(temporary / "release", destination)
        except (OSError, subprocess.SubprocessError):
            if main != commit:
                subprocess.run(["git", "-C", str(root), "update-ref", "refs/heads/main", main, commit],
                               check=False)
            subprocess.run(["git", "-C", str(root), "tag", "-d", tag], check=True)
            raise
    return manifest


def status(root, release_dir, startup):
    current = source_state(root)
    approved = []
    for path in Path(release_dir).glob("*/manifest.json"):
        manifest, _ = verify(path)
        approved.append({key: manifest[key] for key in ("version", "commit", "reviewer", "date", "comment")})
    approved.sort(key=lambda item: item["date"], reverse=True)
    is_approved = startup["clean"] and current["clean"] and current["commit"] == startup["commit"] and any(
        item["commit"] == startup["commit"] for item in approved)
    return {"approved": bool(is_approved), "commit": startup["commit"],
            "clean": current["clean"] and current["commit"] == startup["commit"],
            "releases": approved}

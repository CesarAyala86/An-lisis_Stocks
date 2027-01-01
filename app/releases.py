"""Instalación local de versiones etiquetadas en el repositorio oficial."""
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from . import db

OFFICIAL_REMOTES = frozenset({
    "https://github.com/CesarAyala86/An-lisis_Stocks.git",
    "git@github.com:CesarAyala86/An-lisis_Stocks.git",
})


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True, timeout=90).strip()


def source_state(root):
    try:
        return {"commit": git(root, "rev-parse", "HEAD"),
                "clean": not git(root, "status", "--porcelain", "--untracked-files=normal")}
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "clean": False}


def version_tag(version):
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Versión inválida. Usa MAJOR.MINOR.PATCH")
    return "v" + version


def hashes(root):
    result = {}
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Directorio de publicación inválido")
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("La publicación contiene enlaces simbólicos")
        if path.is_file():
            result[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif not path.is_dir():
            raise ValueError("Archivo de publicación inválido")
    return result


def git_blobs(root, commit):
    raw = subprocess.check_output(
        ["git", "-C", str(root), "ls-tree", "-r", "-z", "--full-tree", commit], timeout=30)
    result = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        mode, kind, sha = metadata.decode().split()
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError("La versión contiene archivos no admitidos")
        result[name.decode("utf-8")] = sha
    return result


def verify(manifest_path, repository):
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("source") != "github" or manifest.get("tag") != version_tag(manifest.get("version")):
        raise ValueError("Publicación anterior o sin origen GitHub")
    commit = manifest.get("commit", "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Commit de publicación inválido")
    snapshot = manifest_path.parent / "source"
    actual = hashes(snapshot)
    if actual != manifest.get("files"):
        raise ValueError("La publicación fue modificada o está incompleta")
    expected = git_blobs(repository, commit)
    if set(actual) != set(expected):
        raise ValueError("Los archivos no corresponden al commit")
    for name, blob in expected.items():
        data = (snapshot / name).read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if digest != blob:
            raise ValueError("El contenido no corresponde al commit: " + name)
    if (snapshot / "VERSION").read_text().strip() != manifest["version"]:
        raise ValueError("Versión de publicación inconsistente")
    return manifest, snapshot


def remote_commit(repository, version):
    tag = version_tag(version)
    if git(repository, "remote", "get-url", "origin") not in OFFICIAL_REMOTES:
        raise ValueError("origin no apunta al repositorio oficial")
    # Las referencias privadas evitan modificar ramas locales o etiquetas locales.
    ref = "refs/seguimiento/publicaciones/" + tag
    git(repository, "fetch", "--no-tags", "origin",
        "+refs/heads/main:refs/remotes/origin/main", "+refs/tags/" + tag + ":" + ref)
    commit = git(repository, "rev-parse", "--verify", ref + "^{commit}")
    main_history = git(repository, "rev-list", "--first-parent", "refs/remotes/origin/main").splitlines()
    if commit not in main_history:
        raise ValueError("La etiqueta no identifica un commit integrado en la línea principal de GitHub")
    if git(repository, "show", commit + ":VERSION") != version:
        raise ValueError("VERSION no coincide con la etiqueta de GitHub")
    return commit


def verify_remote(manifest, repository):
    if remote_commit(repository, manifest["version"]) != manifest["commit"]:
        raise ValueError("La etiqueta de GitHub cambió desde la instalación")


def sync(repository, release_dir, version):
    commit = remote_commit(repository, version)
    release_dir = Path(release_dir)
    release_dir.mkdir(parents=True, exist_ok=True)
    with (release_dir / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for path in release_dir.glob("*/manifest.json"):
            existing = json.loads(path.read_text(encoding="utf-8"))
            if existing.get("source") == "github" and existing.get("version") == version:
                if existing.get("commit") != commit:
                    raise ValueError("Esta versión ya se instaló con otro commit")
                return verify(path, repository)[0]
        destination = release_dir / commit
        if destination.exists():
            raise ValueError("El directorio de publicación ya existe")
        with tempfile.TemporaryDirectory(dir=release_dir) as temporary:
            temporary = Path(temporary)
            archive = temporary / "source.tar"
            with archive.open("wb") as output:
                subprocess.run(["git", "-C", str(repository), "archive", commit],
                               stdout=output, check=True, timeout=60)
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
            manifest = {"source": "github", "tag": version_tag(version), "version": version,
                        "commit": commit, "date": db.timestamp(), "files": hashes(snapshot)}
            path = temporary / "release" / "manifest.json"
            path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            verify(path, repository)
            os.replace(temporary / "release", destination)
    return manifest


def installed(release_dir, repository):
    result = []
    for path in Path(release_dir).glob("*/manifest.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("source") != "github":
            continue  # Conserva las publicaciones locales antiguas sin ejecutarlas.
        manifest, _ = verify(path, repository)
        result.append((manifest, path))
    return sorted(result, key=lambda item: item[0]["date"], reverse=True)


def status(root, release_dir, startup, repository):
    approved = [manifest for manifest, _ in installed(release_dir, repository)]
    current = source_state(root)
    clean = startup["clean"] and current["clean"] and current["commit"] == startup["commit"]
    return {"approved": bool(clean and any(m["commit"] == startup["commit"] for m in approved)),
            "commit": startup["commit"], "clean": bool(clean),
            "releases": [{k: m[k] for k in ("version", "commit", "tag", "date", "source")} for m in approved]}

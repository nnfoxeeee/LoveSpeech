from __future__ import annotations

import hashlib
import json
import shutil
import urllib.request
from collections.abc import Callable
from pathlib import Path

from .config import RESOURCE, atomic_json, data_dir

REPOS = ["MOSS-TTS-Nano-100M-ONNX", "MOSS-Audio-Tokenizer-Nano-ONNX"]


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def resolve_lock(target: Path) -> dict:
    """Explicit maintainer operation; runtime never silently follows main."""
    lock = {}
    for repo in REPOS:
        url = f"https://huggingface.co/api/models/OpenMOSS-Team/{repo}?blobs=true"
        with urllib.request.urlopen(url, timeout=30) as response:
            meta = json.load(response)
        files = []
        for item in meta["siblings"]:
            name = item["rfilename"]
            if not name.endswith((".onnx", ".data", ".model", ".json")):
                continue
            checksum = item.get("lfs", {}).get("sha256")
            if not checksum:
                url = f"https://huggingface.co/OpenMOSS-Team/{repo}/resolve/{meta['sha']}/{name}"
                with urllib.request.urlopen(url, timeout=30) as content:
                    checksum = hashlib.sha256(content.read()).hexdigest()
            files.append({"path": name, "size": item["size"], "sha256": checksum})
        lock[repo] = {"revision": meta["sha"], "files": files}
    atomic_json(target, lock)
    return lock


def read_lock() -> dict:
    path = RESOURCE / "models.lock.json"
    lock = json.loads(path.read_text(encoding="utf-8-sig"))
    if any(not entry.get("revision") or not entry.get("files") for entry in lock.values()):
        raise ValueError(
            "Каталог моделей не зафиксирован. Выполните scripts/models.py lock при доступном Hugging Face."
        )
    return lock


def validate(root: Path | None = None) -> None:
    root = root or data_dir("models")
    for repo, entry in read_lock().items():
        for item in entry["files"]:
            path = root / repo / item["path"]
            if not path.is_file() or path.stat().st_size != item["size"]:
                raise ValueError("Модель отсутствует или повреждена. Откройте раздел «Модели».")
            if item.get("sha256") and digest(path) != item["sha256"]:
                raise ValueError(f"Ошибка контрольной суммы модели: {item['path']}")


def download(progress: Callable[[dict], None]) -> None:
    lock = read_lock()
    total = sum(f["size"] for e in lock.values() for f in e["files"])
    completed = 0
    for repo, entry in lock.items():
        for item in entry["files"]:
            path = data_dir("models") / repo / item["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            if (
                path.exists()
                and path.stat().st_size == item["size"]
                and (not item["sha256"] or digest(path) == item["sha256"])
            ):
                completed += item["size"]
                progress({"bytes": completed, "total": total, "file": item["path"]})
                continue
            part = path.with_suffix(path.suffix + ".part")
            offset = part.stat().st_size if part.exists() else 0
            request = urllib.request.Request(
                f"https://huggingface.co/OpenMOSS-Team/{repo}/resolve/{entry['revision']}/{item['path']}",
                headers={"Range": f"bytes={offset}-"} if offset else {},
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                if response.status != 206:
                    offset = 0
                with part.open("ab" if offset else "wb") as stream:
                    while block := response.read(1024 * 1024):
                        stream.write(block)
                        offset += len(block)
                        progress({"bytes": completed + offset, "total": total, "file": item["path"]})
            if part.stat().st_size != item["size"] or (item["sha256"] and digest(part) != item["sha256"]):
                part.unlink(missing_ok=True)
                raise ValueError("Ошибка проверки скачанного файла модели")
            part.replace(path)
            completed += item["size"]
    validate()


def import_models(source: Path) -> None:
    validate(source)
    for repo in REPOS:
        shutil.copytree(source / repo, data_dir("models") / repo, dirs_exist_ok=True)

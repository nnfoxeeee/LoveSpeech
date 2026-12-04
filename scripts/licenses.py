"""Collect installed runtime licenses for an auditable binary distribution."""

import importlib.metadata as metadata
import json
import shutil
from pathlib import Path

from packaging.requirements import Requirement

DIRECT = [
    "fastapi",
    "uvicorn",
    "wsproto",
    "numpy",
    "onnxruntime",
    "sentencepiece",
    "soundfile",
    "psutil",
    "python-multipart",
    "cryptography",
    "num2words",
    "httpx",
    "imageio-ffmpeg",
]
seen = set()
rows = []
folder = Path("assets/licenses")
folder.mkdir(parents=True, exist_ok=True)


def visit(name):
    dist = metadata.distribution(name)
    canonical = dist.metadata["Name"].lower().replace("_", "-")
    if canonical in seen:
        return
    seen.add(canonical)
    row = {
        "name": dist.metadata["Name"],
        "version": dist.version,
        "license": dist.metadata.get("License-Expression") or dist.metadata.get("License"),
        "classifiers": [c for c in dist.metadata.get_all("Classifier", []) if c.startswith("License")],
        "project_urls": dist.metadata.get_all("Project-URL", []),
    }
    rows.append(row)
    for file in dist.files or []:
        if (
            any(word in str(file).lower() for word in ["license", "copying", "notice"])
            and dist.locate_file(file).is_file()
        ):
            target = folder / canonical / str(file).replace("/", "_").replace("\\", "_")
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(dist.locate_file(file), target)
    for raw in dist.requires or []:
        req = Requirement(raw)
        if req.marker is None or req.marker.evaluate({"extra": ""}):
            visit(req.name)


for name in DIRECT:
    visit(name)
Path("requirements-runtime.lock").write_text(
    "\n".join(f"{r['name']}=={r['version']}" for r in sorted(rows, key=lambda r: r["name"].lower())) + "\n"
)
(folder / "python-packages.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Collected metadata and license texts for {len(rows)} runtime packages")

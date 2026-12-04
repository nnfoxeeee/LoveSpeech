from __future__ import annotations

import argparse
import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.config import BRAND, VERSION
from backend.app.processes import file_lock
from updater.transaction import install, unpack_verified, verify_manifest


def main():
    parser = argparse.ArgumentParser(description="Установка локального подписанного пакета LocalVoice")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--signature", type=Path, required=True)
    args = parser.parse_args()
    if not BRAND.get("update_public_key"):
        raise SystemExit("В этой сборке не задан доверенный публичный ключ обновлений")
    root = args.root.resolve()
    with file_lock(root / "updates.lock", blocking=False):
        manifest = verify_manifest(
            args.manifest.read_bytes(),
            base64.b64decode(args.signature.read_bytes()),
            BRAND["update_public_key"],
            VERSION,
        )
        with tempfile.TemporaryDirectory(prefix="localvoice-update-", dir=root) as temporary:
            stage = Path(temporary)
            print(json.dumps({"phase": "verification"}), flush=True)
            unpack_verified(args.archive, manifest, stage)
            print(json.dumps({"phase": "installation"}), flush=True)
            install(root, stage, manifest)
            print(json.dumps({"phase": "complete", "version": manifest["version"]}), flush=True)


if __name__ == "__main__":
    main()

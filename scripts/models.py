import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import models
from backend.app.config import RESOURCE

parser = argparse.ArgumentParser()
parser.add_argument("command", choices=["lock", "download", "verify", "import"])
parser.add_argument("--source", type=Path)
args = parser.parse_args()
if args.command == "lock":
    models.resolve_lock(RESOURCE / "models.lock.json")
elif args.command == "download":
    models.download(lambda p: print(json.dumps(p), flush=True))
elif args.command == "verify":
    models.validate()
elif args.source:
    models.import_models(args.source)

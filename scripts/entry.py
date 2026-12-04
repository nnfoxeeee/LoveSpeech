"""One frozen runtime, three executable names; multiprocessing spawn remains supported."""

import multiprocessing
import sys
from pathlib import Path


def main():
    if "--self-test" in sys.argv:
        import tempfile

        from backend.app.main import create_app
        from backend.app.storage import Storage

        with tempfile.TemporaryDirectory() as folder:
            storage = Storage(Path(folder) / "test.db")
            assert len(create_app(storage=storage).routes) >= 20
            storage.close()
        return
    name = Path(sys.executable).stem
    if "Backend" in name:
        from backend.app.main import serve

        serve()
    elif "Updater" in name:
        from updater.main import main as update

        update()
    elif "Register" in name:
        import runpy

        from backend.app.config import RESOURCE

        runpy.run_path(str(RESOURCE / "scripts/register_host.py"), run_name="__main__")
    else:
        import runpy

        from backend.app.config import RESOURCE

        runpy.run_path(str(RESOURCE / "native-host/host.py"), run_name="__main__")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()

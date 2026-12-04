import importlib.util
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location(
    "localvoice_host", Path(__file__).resolve().parents[1] / "native-host/host.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
host = module.Host()
try:
    info = host.handle(module.NativeRequest(command="open_studio"))
    webbrowser.open(info["url"] + "/#token=" + info["token"])
    import time

    time.sleep(15)
finally:
    host.release()

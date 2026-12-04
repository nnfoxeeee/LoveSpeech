"""Install and uninstall in an isolated workspace; preserve prior native-host registrations."""

import json
import subprocess
import sys
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.config import BRAND, ROOT

destination = ROOT / ".runtime/installer-qa"
if destination.exists():
    raise SystemExit("Use a fresh installer-qa destination; existing data is not removed automatically")
uninstall_key = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{B1E08EA9-55C7-41A1-B550-5879DAD179E4}_is1"
)
try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, uninstall_key):
        raise SystemExit("A LocalVoice installation already exists; skip isolated install QA")
except FileNotFoundError:
    pass
browsers = [
    "Google\\Chrome",
    "Microsoft\\Edge",
    "Chromium",
    "BraveSoftware\\Brave-Browser",
    "Yandex\\YandexBrowser",
]
previous = {}
for browser in browsers:
    path = f"Software\\{browser}\\NativeMessagingHosts\\{BRAND['native_host']}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            previous[path] = winreg.QueryValueEx(key, "")
    except FileNotFoundError:
        previous[path] = None
try:
    result = subprocess.run(
        [
            str(ROOT / "dist/LocalVoice-Setup-x64.exe"),
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            f"/DIR={destination}",
            f"/LOG={ROOT / '.runtime/installer-qa.log'}",
        ],
        timeout=120,
    )
    assert result.returncode == 0
    manifest = json.loads((destination / "app/native-host.json").read_text(encoding="utf-8"))
    assert Path(manifest["path"]).is_file()
    assert manifest["allowed_origins"] == [f"chrome-extension://{BRAND['extension_id']}/"]
    subprocess.run([str(destination / "app/LocalVoice.Backend.exe"), "--self-test"], check=True, timeout=30)
    for folder in ["models", "data", "voices"]:
        (destination / folder).mkdir()
        (destination / folder / "keep.txt").write_text("user data must survive")
    subprocess.run(
        [str(destination / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
        check=True,
        timeout=120,
    )
    for folder in ["models", "data", "voices"]:
        assert (destination / folder / "keep.txt").read_text() == "user data must survive"
    print("Installer registration, EXE self-test, uninstall and user-data preservation passed")
finally:
    for path, value in previous.items():
        if value is None:
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
            except FileNotFoundError:
                pass
        else:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
                winreg.SetValueEx(key, "", 0, value[1], value[0])

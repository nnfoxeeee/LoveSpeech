from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
import psutil

from backend.app.config import BRAND, ROOT, VERSION, home
from backend.app.processes import file_lock
from backend.app.schemas import NativeRequest

MAX_MESSAGE = 1024 * 1024


def read_exact(stream, size: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < size:
        part = stream.read(size - len(chunks))
        if not part:
            if not chunks:
                return b""
            raise ValueError("Неполное Native Messaging сообщение")
        chunks.extend(part)
    return bytes(chunks)


def read_message(stream) -> dict | None:
    header = read_exact(stream, 4)
    if not header:
        return None
    size = struct.unpack("<I", header)[0]
    if not 0 < size <= MAX_MESSAGE:
        raise ValueError("Превышен размер сообщения")
    payload = read_exact(stream, size)
    if len(payload) != size:
        raise ValueError("Неполное сообщение")
    return json.loads(payload)


def write_message(stream, value: dict) -> None:
    body = json.dumps(value, ensure_ascii=False).encode("utf-8")
    if len(body) > MAX_MESSAGE:
        raise ValueError("Ответ слишком большой")
    stream.write(struct.pack("<I", len(body)) + body)
    stream.flush()


def connection() -> dict | None:
    try:
        info = json.loads((home() / "connection.json").read_text())
        process = psutil.Process(info["pid"])
        if abs(process.create_time() - info["created"]) > 0.01:
            return None
        response = httpx.get(
            info["url"] + "/api/status",
            headers={"Authorization": "Bearer " + info["token"]},
            timeout=0.5,
            trust_env=False,
        )
        if response.status_code == 200 and response.json()["api_version"] == 1:
            return info
    except (OSError, ValueError, psutil.Error, httpx.HTTPError, KeyError):
        pass
    return None


def ensure_backend() -> dict:
    with file_lock(home() / "bootstrap.lock"):
        info = connection()
        if info:
            return info
        executable = ROOT / "LocalVoice.Backend.exe"
        command = [str(executable)] if executable.is_file() else [sys.executable, "-m", "backend.app.main"]
        logdir = home() / "logs"
        logdir.mkdir(exist_ok=True)
        with (logdir / "backend.log").open("ab") as log:
            child = subprocess.Popen(
                command,
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        for _ in range(120):
            info = connection()
            if info:
                return info
            if child.poll() is not None:
                raise ValueError("Не удалось запустить LocalVoice. Проверьте журнал backend.log.")
            time.sleep(0.1)
        child.terminate()
        child.wait(timeout=5)
        raise ValueError("Превышено время запуска LocalVoice")


class Host:
    def __init__(self):
        self.info = None
        self.session = None

    def api(self, method: str, path: str) -> dict:
        if not self.info:
            raise ValueError("Нет активной сессии")
        with httpx.Client(trust_env=False, timeout=5) as client:
            response = client.request(
                method, self.info["url"] + path, headers={"Authorization": "Bearer " + self.info["token"]}
            )
        response.raise_for_status()
        return response.json()

    def handle(self, request: NativeRequest) -> dict:
        cmd = request.command
        if cmd == "get_status":
            info = connection()
            return {"state": "READY" if info else "STOPPED", "version": VERSION}
        if cmd in {"start_session", "start_backend", "get_connection_info", "open_studio"}:
            self.info = ensure_backend()
            if not self.session:
                self.session = self.api("POST", "/api/sessions")["id"]
            else:
                self.api("POST", f"/api/sessions/{self.session}/heartbeat")
            return {**self.info, "session": self.session, "api_version": 1}
        if cmd == "release_session":
            self.release()
            return {"state": "STOPPED"}
        if cmd == "shutdown":
            self.info = self.info or connection()
            if self.info:
                self.api("POST", "/api/shutdown")
            self.session = None
            return {"state": "SHUTTING_DOWN"}
        if cmd == "prepare_update":
            self.info = self.info or connection()
            if self.info:
                self.api("POST", "/api/shutdown")
            self.session = None
            return {"ready": True}
        if cmd == "install_update":
            if not BRAND.get("update_public_key") or not BRAND.get("github_owner"):
                raise ValueError(
                    "Обновления не настроены владельцем сборки: отсутствует доверенный ключ или репозиторий"
                )
            raise ValueError(
                "Установите проверенный пакет через LocalVoice.Updater.exe; координация обновления расширения ещё не подтверждена"
            )
        raise ValueError("Недопустимая команда")

    def release(self):
        if self.session and self.info:
            try:
                self.api("DELETE", f"/api/sessions/{self.session}")
            except httpx.HTTPError:
                pass
        self.session = None


def main():
    if os.name == "nt":
        import msvcrt

        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    host = Host()
    try:
        while value := read_message(sys.stdin.buffer):
            try:
                request = NativeRequest.model_validate(value)
                result = host.handle(request)
                write_message(sys.stdout.buffer, {"id": request.id, "ok": True, "result": result})
            except Exception as exc:
                print(str(exc), file=sys.stderr)
                write_message(sys.stdout.buffer, {"id": value.get("id", ""), "ok": False, "error": str(exc)})
    finally:
        host.release()


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    main()

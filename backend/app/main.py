from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import uuid
from contextlib import asynccontextmanager

import psutil
import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import audio_component, models
from .audio import convert, ffmpeg
from .config import BRAND, RESOURCE, VERSION, atomic_json, data_dir, home
from .lifecycle import Runtime
from .schemas import Playback, Settings, Synthesis
from .storage import Storage


def create_app(token: str | None = None, storage: Storage | None = None) -> FastAPI:
    token = token or secrets.token_urlsafe(32)
    runtime = Runtime(storage or Storage())

    @asynccontextmanager
    async def lifespan(app):
        async def watch():
            while True:
                if runtime.tick():
                    server = getattr(app.state, "server", None)
                    if server:
                        server.should_exit = True
                    return
                await asyncio.sleep(0.2)

        task = asyncio.create_task(watch())
        yield
        task.cancel()
        runtime.close()

    app = FastAPI(
        title=BRAND["name"],
        version=VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.runtime = runtime
    app.state.token = token
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def security(request: Request, call_next):
        origin = request.headers.get("origin")
        extension_origin = "chrome-extension://" + BRAND.get("extension_id", "")
        if origin and origin not in {str(request.base_url).rstrip("/"), extension_origin}:
            return JSONResponse({"detail": "Доступ с этого сайта запрещён"}, status_code=403)
        if request.url.path.startswith("/api/"):
            candidate = request.headers.get("authorization", "").removeprefix("Bearer ")
            if not secrets.compare_digest(candidate, token):
                return JSONResponse(
                    {"detail": "Нет доступа. Откройте студию через расширение."}, status_code=401
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self' https://api.github.com; media-src 'self' blob:; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        )
        return response

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": str(exc.args[0])}, status_code=404)

    @app.exception_handler(Exception)
    async def internal_error(request, exc):
        import logging

        logging.getLogger("localvoice").exception("Operation failed", exc_info=exc)
        return JSONResponse(
            {"detail": "Не удалось выполнить операцию. Проверьте аудиофайл и журнал диагностики."},
            status_code=500,
        )

    @app.get("/api/status")
    async def status():
        return {
            "state": runtime.state,
            "version": VERSION,
            "api_version": 1,
            "sessions": len(runtime.sessions),
            "model_loaded": runtime.process is not None,
            "model_progress": runtime.model_progress,
            "brand": {k: v for k, v in BRAND.items() if k != "update_public_key"},
        }

    @app.post("/api/sessions")
    async def session():
        return {"id": runtime.session()}

    @app.post("/api/sessions/{key}/heartbeat")
    async def heartbeat(key: str):
        if not runtime.touch(key):
            raise HTTPException(410, "Сессия истекла. Откройте студию заново.")
        return {"ok": True}

    @app.delete("/api/sessions/{key}")
    async def release(key: str):
        runtime.release(key)
        return {"ok": True}

    @app.post("/api/shutdown")
    async def shutdown():
        runtime.stopping = True
        return {"ok": True}

    @app.get("/api/settings")
    async def settings():
        return runtime.storage.settings()

    @app.put("/api/settings")
    async def save_settings(value: Settings):
        if runtime.active:
            raise HTTPException(409, "Остановите генерацию перед изменением настроек")
        runtime.storage.put("settings", "main", value.model_dump())
        runtime.stop_worker()
        return value

    def get_job(key: str) -> dict:
        try:
            return runtime.job(key)
        except ValueError:
            raise HTTPException(404, "Задача не найдена") from None

    @app.get("/api/jobs")
    async def jobs():
        return [runtime.jobs[k] for k in runtime.order]

    @app.post("/api/jobs")
    async def add(request: Synthesis):
        return runtime.add(request)

    @app.get("/api/jobs/{key}")
    async def job(key: str):
        return get_job(key)

    @app.post("/api/jobs/{key}/start")
    async def start(key: str):
        item = get_job(key)
        if item["state"] != "waiting":
            return runtime.add(Synthesis(text=item["text"], voice=item["voice"]))
        item["run"] = True
        return item

    @app.post("/api/jobs/{key}/cancel")
    async def cancel(key: str):
        item = get_job(key)
        if item["state"] in {"waiting", "loading", "generating"} and key in runtime.jobs:
            runtime.cancel(key)
        else:
            item["playback"] = "completed"
            runtime.save(item)
        return {"ok": True}

    @app.post("/api/jobs/{key}/playback")
    async def playback(key: str, value: Playback):
        item = get_job(key)
        item["playback"] = value.state
        if value.state == "completed" and item["state"] == "ready":
            item["state"] = "completed"
        runtime.save(item)
        return {"ok": True}

    @app.delete("/api/jobs/{key}")
    async def remove_job(key: str):
        get_job(key)
        runtime.cancel(key)
        runtime.jobs.pop(key)
        runtime.order.remove(key)
        runtime.storage.delete("queue", key)
        return {"ok": True}

    @app.put("/api/queue/order")
    async def order(request: Request):
        keys = await request.json()
        if not isinstance(keys, list) or set(keys) != set(runtime.order) or len(keys) != len(runtime.order):
            raise HTTPException(400, "Неверный порядок очереди")
        runtime.order = keys
        return {"ok": True}

    @app.get("/api/audio/{key}/{filename}")
    async def audio(key: str, filename: str):
        if not re.fullmatch(r"[a-f0-9]{32}", key) or not re.fullmatch(r"(?:\d+|full)\.wav", filename):
            raise HTTPException(400, "Недопустимый путь")
        path = runtime.folder(get_job(key)) / filename
        if not path.is_file():
            raise HTTPException(404, "Аудиофайл отсутствует")
        return FileResponse(path, media_type="audio/wav")

    @app.get("/api/export/{key}/{fmt}")
    async def export(key: str, fmt: str, bitrate: int = 192):
        if fmt not in {"wav", "mp3", "flac", "ogg"} or bitrate not in {96, 128, 192, 256, 320}:
            raise HTTPException(400, "Недопустимый формат")
        item = get_job(key)
        source = runtime.folder(item) / "full.wav"
        if not source.exists():
            raise HTTPException(409, "Генерация ещё не завершена")
        target = source.with_suffix("." + fmt)
        if fmt != "wav":
            runtime.maintenance = True
            try:
                args = [ffmpeg(), "-nostdin", "-v", "error", "-y", "-i", str(source)]
                if fmt in {"mp3", "ogg"}:
                    args += ["-b:a", f"{bitrate}k"]
                await asyncio.to_thread(
                    subprocess.run,
                    args + [str(target)],
                    check=True,
                    capture_output=True,
                    timeout=120,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            finally:
                runtime.maintenance = False
        return FileResponse(target, filename=f"LocalVoice-{key[:8]}.{fmt}")

    @app.get("/api/history")
    async def history():
        return runtime.storage.list("history")

    @app.delete("/api/history/{key}")
    async def remove_history(key: str):
        if runtime.active == key:
            raise HTTPException(409, "Остановите активную задачу")
        row = runtime.storage.get("history", key)
        if not row:
            raise HTTPException(404, "Запись не найдена")
        runtime.storage.delete("history", key)
        runtime.storage.delete("queue", key)
        runtime.jobs.pop(key, None)
        if key in runtime.order:
            runtime.order.remove(key)
        shutil.rmtree(data_dir("audio") / key, ignore_errors=True)
        return {"ok": True}

    @app.get("/api/voices")
    async def voices():
        builtins = []
        manifest = data_dir("models") / "MOSS-TTS-Nano-100M-ONNX" / "browser_poc_manifest.json"
        if manifest.is_file():
            builtins = [
                {"id": v["voice"], "name": v["voice"], "builtin": True}
                for v in json.loads(manifest.read_text(encoding="utf-8"))["builtin_voices"]
            ]
        return builtins + runtime.storage.list("voices")

    @app.post("/api/voices")
    async def create_voice(
        file: UploadFile = File(),
        name: str = Form(min_length=1, max_length=80),
        consent: bool = Form(),
        start: float = Form(default=0, ge=0),
        end: float | None = Form(default=None),
        normalize: bool = Form(default=False),
        denoise: bool = Form(default=False),
    ):
        if not consent:
            raise HTTPException(400, "Подтвердите право использования голоса")
        if end is not None and end <= start:
            raise HTTPException(400, "Конец образца должен быть позже начала")
        key = uuid.uuid4().hex
        folder = data_dir("voices") / key
        folder.mkdir()
        source = folder / "original"
        runtime.maintenance = True
        try:
            count = 0
            with source.open("wb") as stream:
                while block := await file.read(1024 * 1024):
                    count += len(block)
                    if count > 50 * 1024 * 1024:
                        raise HTTPException(413, "Максимальный размер образца — 50 МБ")
                    stream.write(block)
            info = await asyncio.to_thread(
                convert,
                source,
                folder / "prepared.wav",
                start=start,
                end=end,
                normalize=normalize,
                denoise=denoise,
            )
            result = {
                "id": key,
                "name": name,
                "created": time.time(),
                "favorite": False,
                "consent": True,
                "model": "MOSS-TTS-Nano-100M-ONNX",
                **info,
            }
            runtime.storage.put("voices", key, result)
            return result
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        finally:
            runtime.maintenance = False

    @app.patch("/api/voices/{key}")
    async def rename_voice(key: str, request: Request):
        row = runtime.storage.get("voices", key)
        if not row:
            raise HTTPException(404, "Голос не найден")
        value = await request.json()
        if set(value) - {"name", "favorite"}:
            raise HTTPException(400, "Недопустимые поля")
        if "name" in value and (
            not isinstance(value["name"], str) or not 1 <= len(value["name"].strip()) <= 80
        ):
            raise HTTPException(400, "Введите название голоса")
        if "favorite" in value and not isinstance(value["favorite"], bool):
            raise HTTPException(400, "Недопустимое значение")
        row.update(value)
        runtime.storage.put("voices", key, row)
        return row

    @app.get("/api/voices/{key}/sample")
    async def sample(key: str):
        if not runtime.storage.get("voices", key):
            raise HTTPException(404, "Голос не найден")
        return FileResponse(data_dir("voices") / key / "prepared.wav", media_type="audio/wav")

    @app.delete("/api/voices/{key}")
    async def delete_voice(key: str):
        if not runtime.storage.get("voices", key):
            raise HTTPException(404, "Голос не найден")
        if runtime.active and runtime.jobs[runtime.active]["voice"] == key:
            raise HTTPException(409, "Сначала остановите генерацию этим голосом")
        runtime.storage.delete("voices", key)
        shutil.rmtree(data_dir("voices") / key, ignore_errors=True)
        return {"ok": True}

    @app.get("/api/models")
    async def model_status():
        try:
            lock = models.read_lock()
            installed = all(
                (data_dir("models") / repo / f["path"]).is_file()
                for repo, e in lock.items()
                for f in e["files"]
            )
            return {
                "installed": installed,
                "lock": lock,
                "loaded": runtime.process is not None,
                "progress": runtime.model_progress,
            }
        except ValueError as exc:
            return {"installed": False, "error": str(exc), "progress": runtime.model_progress}

    @app.get("/api/audio-component")
    async def audio_component_status():
        try:
            ffmpeg()
            installed = True
        except ValueError:
            installed = False
        return {
            "installed": installed,
            "progress": getattr(runtime, "audio_progress", {}),
            "size": audio_component.ARCHIVE_SIZE,
            "version": "9.0.2",
        }

    @app.post("/api/audio-component/download")
    async def download_audio_component():
        if runtime.maintenance or runtime.active:
            raise HTTPException(409, "Сначала завершите текущую операцию")
        runtime.maintenance = True
        runtime.audio_progress = {"state": "downloading", "bytes": 0, "total": audio_component.ARCHIVE_SIZE}

        def run():
            try:
                audio_component.download(lambda value: runtime.audio_progress.update(value))
            except Exception as exc:
                runtime.audio_progress.update(state="error", error=str(exc))
            finally:
                runtime.maintenance = False

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True}

    @app.post("/api/models/download")
    async def download_models():
        if runtime.maintenance or runtime.active:
            raise HTTPException(409, "Другая операция уже выполняется")
        runtime.maintenance = True

        def run():
            try:
                models.download(lambda p: runtime.model_progress.update(p, state="downloading"))
                runtime.model_progress["state"] = "completed"
            except Exception as exc:
                runtime.model_progress.update(state="error", error=str(exc))
            finally:
                runtime.maintenance = False

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True}

    @app.post("/api/models/verify")
    async def verify():
        await asyncio.to_thread(models.validate)
        return {"ok": True}

    @app.post("/api/models/unload")
    async def unload():
        if runtime.active:
            raise HTTPException(409, "Остановите генерацию")
        runtime.stop_worker()
        return {"ok": True}

    @app.get("/api/diagnostics")
    async def diagnostics():
        import onnxruntime

        process = psutil.Process()
        processes = [process] + process.children(recursive=True)
        return {
            "version": VERSION,
            "os": platform.platform(),
            "cpu": platform.processor(),
            "cores": psutil.cpu_count(logical=False),
            "threads": psutil.cpu_count(),
            "ram_bytes": psutil.virtual_memory().total,
            "processes": [{"pid": p.pid, "rss": p.memory_info().rss} for p in processes if p.is_running()],
            "onnxruntime": onnxruntime.__version__,
            "providers": onnxruntime.get_available_providers(),
            "sessions": len(runtime.sessions),
            "state": runtime.state,
            "metrics": runtime.metrics,
            "uptime_seconds": time.monotonic() - runtime.created,
        }

    @app.post("/api/handoff")
    async def handoff(request: Synthesis):
        key = secrets.token_urlsafe(24)
        runtime.handoffs[key] = {"text": request.text, "expires": time.time() + 60}
        return {"id": key}

    @app.get("/api/handoff/{key}")
    async def receive(key: str):
        row = runtime.handoffs.pop(key, None)
        if not row or row["expires"] < time.time():
            raise HTTPException(404, "Передача текста истекла")
        return {k: v for k, v in row.items() if k != "expires"}

    from .chat_api import router

    app.state.export_audio = export
    app.include_router(router(runtime))
    from .updates import router as updates_router

    app.include_router(updates_router(runtime))

    static = RESOURCE / "frontend" / "dist"
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="studio")
    return app


def serve() -> None:
    from .location import pending_move
    from .processes import file_lock

    if pending_move():
        raise ValueError("Подготовлен перенос данных. Запустите Lovox через ярлык для его завершения.")
    with file_lock(home() / "server.lock", blocking=False):
        token = secrets.token_urlsafe(32)
        app = create_app(token)
        listener = socket.socket()
        try:
            listener.bind(("127.0.0.1", 8765))
        except OSError:
            listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        listener.setblocking(False)
        port = listener.getsockname()[1]
        info = {
            "url": f"http://127.0.0.1:{port}",
            "token": token,
            "pid": os.getpid(),
            "created": psutil.Process().create_time(),
            "version": VERSION,
        }
        atomic_json(home() / "connection.json", info)
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="warning", access_log=False, timeout_graceful_shutdown=5)
        )
        app.state.server = server
        try:
            server.run(sockets=[listener])
        finally:
            listener.close()
            (home() / "connection.json").unlink(missing_ok=True)


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    serve()

from __future__ import annotations

import multiprocessing as mp
import queue
import secrets
import shutil
import time
import uuid
from multiprocessing.process import BaseProcess
from multiprocessing.queues import Queue

from .config import data_dir
from .engines.moss import worker_main
from .schemas import Settings, State, Synthesis
from .storage import Storage
from .text import normalize


class Runtime:
    def __init__(self, storage: Storage):
        self.storage = storage
        self.sessions: dict[str, float] = {}
        self.jobs: dict[str, dict] = {j["id"]: j for j in storage.list("queue")}
        self.order = list(reversed(self.jobs))
        for job in self.jobs.values():
            if job["state"] not in {"completed", "error", "cancelled", "waiting"}:
                job["state"] = "cancelled"
        self.state = State.READY
        self.process: BaseProcess | None = None
        self.inbox: Queue | None = None
        self.outbox: Queue | None = None
        self.active: str | None = None
        self.idle_since = time.monotonic()
        self.stopping = False
        self.model_progress: dict = {}
        self.maintenance = False
        self.metrics: dict = {}
        self.audio_progress: dict = {}
        self.handoffs: dict[str, dict] = {}
        self.created = time.monotonic()

    def session(self) -> str:
        key = secrets.token_urlsafe(24)
        self.sessions[key] = time.monotonic() + 30
        return key

    def touch(self, key: str) -> bool:
        if key not in self.sessions:
            return False
        self.sessions[key] = time.monotonic() + 30
        return True

    def release(self, key: str) -> None:
        self.sessions.pop(key, None)

    def add(self, request: Synthesis) -> dict:
        if self.stopping or self.maintenance:
            raise ValueError("Приложение завершает работу или обслуживается")
        if len([j for j in self.jobs.values() if j["state"] == "waiting"]) >= 100:
            raise ValueError("Очередь заполнена")
        settings = self.storage.settings()
        text = normalize(request.text, settings)
        if not text:
            raise ValueError("После обработки текст пуст")
        job: dict = {
            "id": uuid.uuid4().hex,
            "text": request.text,
            "prepared": text,
            "voice": request.voice,
            "state": "waiting",
            "chunks": [],
            "progress": 0,
            "created": time.time(),
            "playback": "pending",
            "run": request.start,
            "history": settings.history,
            "error": None,
        }
        self.jobs[job["id"]] = job
        self.order.append(job["id"])
        self.save(job)
        self.idle_since = time.monotonic()
        return job

    def save(self, job: dict) -> None:
        if job["history"]:
            self.storage.put("queue", job["id"], job)

    def spawn(self, settings: Settings) -> None:
        context = mp.get_context("spawn")
        self.inbox = context.Queue(maxsize=2)
        self.outbox = context.Queue(maxsize=32)
        threads = settings.threads
        if settings.mode == "economy":
            threads = min(threads, 2)
        self.process = context.Process(
            target=worker_main, args=(self.inbox, self.outbox, threads), daemon=True
        )
        self.process.start()

    def stop_worker(self) -> None:
        if self.process:
            if self.process.is_alive():
                self.process.terminate()
            self.process.join(timeout=3)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(timeout=3)
            self.process.close()
            self.process = None
        for channel in (self.inbox, self.outbox):
            if channel:
                channel.cancel_join_thread()
                channel.close()
        self.inbox = self.outbox = None

    def cancel(self, key: str) -> None:
        job = self.jobs[key]
        if self.active == key:
            self.stop_worker()
            self.active = None
        job["state"] = "cancelled"
        job["playback"] = "completed"
        job["run"] = False
        self.save(job)

    def tick(self) -> bool:
        now = time.monotonic()
        self.handoffs = {key: value for key, value in self.handoffs.items() if value["expires"] > time.time()}
        self.sessions = {key: expiry for key, expiry in self.sessions.items() if expiry > now}
        if not self.sessions:
            # A vanished browser cannot leave generation or playback owning the process forever.
            for job in list(self.jobs.values()):
                if job["state"] in {"loading", "generating", "ready"} or job["playback"] in {
                    "playing",
                    "paused",
                }:
                    self.cancel(job["id"])
        if self.outbox:
            for _ in range(64):
                try:
                    event = self.outbox.get_nowait()
                except queue.Empty:
                    break
                if event["id"] not in self.jobs:
                    continue
                job = self.jobs[event["id"]]
                if job["state"] == "cancelled":
                    continue
                kind = event["type"]
                if kind == "loading":
                    self.state = State.LOADING_MODEL
                    job["state"] = "loading"
                elif kind == "loaded":
                    self.metrics["model_load_seconds"] = event["seconds"]
                elif kind == "chunk":
                    job["state"] = "generating"
                    self.state = State.GENERATING
                    job["chunks"].append(event)
                    job["progress"] = event["progress"]
                    if len(job["chunks"]) == 1:
                        self.metrics["first_audio_seconds"] = time.monotonic() - job["started_monotonic"]
                elif kind == "done":
                    job["state"] = "ready"
                    job["duration"] = event["duration"]
                    self.metrics["rtf"] = event["seconds"] / max(event["duration"], 0.001)
                    self.active = None
                    if job["history"]:
                        self.storage.put("history", job["id"], job)
                elif kind == "error":
                    job["state"] = "error"
                    job["error"] = event["error"]
                    self.state = State.ERROR
                    self.active = None
                self.save(job)
        if self.process and not self.process.is_alive() and self.active:
            job = self.jobs[self.active]
            job.update(
                state="error", error="Процесс синтеза завершился. Проверьте модель и доступную память."
            )
            self.save(job)
            self.active = None
            self.stop_worker()
        if not self.active and self.sessions and not self.maintenance and not self.stopping:
            next_job = next(
                (
                    self.jobs[k]
                    for k in self.order
                    if self.jobs[k]["state"] == "waiting" and self.jobs[k]["run"]
                ),
                None,
            )
            if next_job:
                if self.process is None:
                    self.spawn(self.storage.settings())
                self.active = next_job["id"]
                next_job["state"] = "loading"
                next_job["started_monotonic"] = time.monotonic()
                reference = self.storage.get("voices", next_job["voice"])
                assert self.inbox is not None
                self.inbox.put(
                    {
                        "id": self.active,
                        "text": next_job["prepared"],
                        "voice": next_job["voice"],
                        "reference": str(data_dir("voices") / reference["id"] / "prepared.wav")
                        if reference
                        else None,
                    }
                )
        busy = bool(self.sessions or self.active or self.maintenance)
        if busy:
            self.idle_since = now
        elif now - self.idle_since >= 3:
            return True
        if not self.active:
            playing = any(j["playback"] == "playing" for j in self.jobs.values())
            paused = any(j["playback"] == "paused" for j in self.jobs.values())
            self.state = State.PLAYING if playing else State.PAUSED if paused else State.READY
        return self.stopping

    def close(self) -> None:
        self.state = State.SHUTTING_DOWN
        self.stop_worker()
        for job in self.jobs.values():
            if not job["history"]:
                shutil.rmtree(data_dir("audio") / job["id"], ignore_errors=True)
        self.storage.close()

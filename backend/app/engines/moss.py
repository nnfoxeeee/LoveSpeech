from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Protocol

import numpy as np
import soundfile as sf

from ..config import RESOURCE, data_dir
from ..models import digest, validate


class Engine(Protocol):
    def generate(self, text: str, voice: str, output: Path, emit: object) -> dict: ...


def worker_main(inbox, outbox, threads: int) -> None:
    """The process owns all ORT sessions; termination cancels even a stuck native call."""
    import multiprocessing
    import os
    import threading

    parent = multiprocessing.parent_process()

    def watch_parent():
        while parent is not None:
            if not parent.is_alive():
                os._exit(0)
            time.sleep(1)

    threading.Thread(target=watch_parent, daemon=True).start()
    runtime = None
    while request := inbox.get():
        job_id = request["id"]
        full = None
        try:
            if runtime is None:
                outbox.put({"id": job_id, "type": "loading"})
                started = time.perf_counter()
                validate()
                sys.path.insert(0, str(RESOURCE / "vendor" / "moss"))
                from onnx_tts_runtime import OnnxTtsRuntime

                runtime = OnnxTtsRuntime(
                    model_dir=data_dir("models"),
                    thread_count=threads,
                    execution_provider="cpu",
                    output_dir=data_dir("cache"),
                )
                outbox.put({"id": job_id, "type": "loaded", "seconds": time.perf_counter() - started})
            voice = request["voice"]
            reference = request.get("reference")
            if reference:
                key = digest(Path(reference)) + "-" + digest(runtime.codec_meta_path)
                cache = data_dir("cache") / (key + ".json")
                if cache.exists():
                    codes = json.loads(cache.read_text(encoding="utf-8"))
                else:
                    codes = runtime.encode_reference_audio(reference)
                    cache.write_text(json.dumps(codes), encoding="utf-8")
            else:
                codes = runtime.resolve_prompt_audio_codes(voice=voice, prompt_audio_path=None)
            texts = runtime.split_voice_clone_text(request["text"], max_tokens=75)
            folder = Path(request.get("output_dir") or data_dir("audio") / job_id)
            folder.mkdir(parents=True, exist_ok=True)
            rate = int(runtime.codec_meta["codec_config"]["sample_rate"])
            full = sf.SoundFile(
                folder / "full.wav",
                mode="w",
                samplerate=rate,
                channels=int(runtime.codec_meta["codec_config"]["channels"]),
                subtype="PCM_16",
            )
            total_samples = 0
            started = time.perf_counter()
            for index, text in enumerate(texts):
                result = runtime.synthesize_single_chunk(text=text, prompt_audio_codes=codes, streaming=True)
                waveform = np.asarray(result["waveform"], dtype=np.float32)
                if not waveform.size:
                    raise ValueError("Нейросеть вернула пустое аудио")
                filename = f"{index}.wav"
                sf.write(folder / filename, waveform, rate, subtype="PCM_16")
                full.write(waveform)
                total_samples += len(waveform)
                outbox.put(
                    {
                        "id": job_id,
                        "type": "chunk",
                        "index": index,
                        "text": text,
                        "file": filename,
                        "duration": len(waveform) / rate,
                        "progress": (index + 1) / len(texts),
                        "elapsed": time.perf_counter() - started,
                    }
                )
            full.close()
            outbox.put(
                {
                    "id": job_id,
                    "type": "done",
                    "duration": total_samples / rate,
                    "seconds": time.perf_counter() - started,
                }
            )
        except Exception as exc:
            import traceback

            traceback.print_exc(file=sys.stderr)
            outbox.put({"id": job_id, "type": "error", "error": str(exc)})
        finally:
            if full is not None:
                full.close()

"""Real speech/cloning benchmark. Never substitutes audio when weights are unavailable."""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.config import RESOURCE, data_dir
from backend.app.models import validate

parser = argparse.ArgumentParser()
parser.add_argument("--reference", type=Path)
parser.add_argument("--voice", default="Ava")
args = parser.parse_args()
validate()
sys.path.insert(0, str(RESOURCE / "vendor/moss"))
from onnx_tts_runtime import OnnxTtsRuntime  # noqa: E402

started = time.perf_counter()
runtime = OnnxTtsRuntime(model_dir=data_dir("models"), thread_count=2, execution_provider="cpu")
loaded = time.perf_counter()
report = {"load_seconds": loaded - started, "providers": runtime.ort_providers, "cases": []}
for language, text in [
    ("ru", "Доброе утро! Это проверка локального синтеза русской речи."),
    ("en", "Good morning. This is a local speech synthesis test."),
]:
    begin = time.perf_counter()
    result = runtime.synthesize(
        text=text,
        voice=args.voice,
        prompt_audio_path=str(args.reference) if args.reference else None,
        output_audio_path=data_dir("benchmarks") / f"{language}.wav",
        enable_wetext=False,
        enable_normalize_tts_text=False,
        streaming=True,
    )
    duration = len(result["waveform"]) / result["sample_rate"]
    assert duration > 0.1 and abs(result["waveform"]).max() > 0.001
    report["cases"].append(
        {
            "language": language,
            "seconds": time.perf_counter() - begin,
            "audio_seconds": duration,
            "path": result["audio_path"],
        }
    )
(data_dir("benchmarks") / "report.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))

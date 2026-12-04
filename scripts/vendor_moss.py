import shutil
from pathlib import Path

src = Path("vendor/MOSS-TTS-Nano")
dst = Path("vendor/moss")
dst.mkdir(parents=True, exist_ok=True)
for name in [
    "ort_cpu_runtime.py",
    "onnx_tts_runtime.py",
    "text_normalization_pipeline.py",
    "tts_robust_normalizer_single_script.py",
    "LICENSE",
]:
    shutil.copyfile(src / name, dst / name)
p = dst / "onnx_tts_runtime.py"
s = p.read_text(encoding="utf-8")
s = s.replace("import torch\nimport torchaudio", "import soundfile as sf\nimport subprocess\nimport shutil")
s = s.replace(
    "from moss_tts_nano.defaults import DEFAULT_OUTPUT_DIR",
    'DEFAULT_OUTPUT_DIR = Path.cwd() / "generated_audio"',
)
a = s.index("        waveform, sample_rate = torchaudio.load")
b = s.index("\n    def encode_reference_audio", a)
s = (
    s[:a]
    + """        path = Path(reference_audio_path).resolve()
        audio, rate = sf.read(path, dtype="float32", always_2d=True)
        target_rate = int(self.codec_meta["codec_config"]["sample_rate"])
        channels = int(self.codec_meta["codec_config"]["channels"])
        if rate != target_rate or audio.shape[1] != channels:
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise ValueError("Reference must be 48 kHz stereo WAV, or FFmpeg must be installed")
            result = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(path),
                                     "-f", "f32le", "-ar", str(target_rate), "-ac", str(channels), "pipe:1"],
                                    check=True, capture_output=True, timeout=60,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            audio = np.frombuffer(result.stdout, dtype="<f4").reshape(-1, channels)
        return np.ascontiguousarray(audio.T[None, :, :], dtype=np.float32)
"""
    + s[b:]
)
p.write_text(s, encoding="utf-8")
(dst / "UPSTREAM.json").write_text(
    '{"repository":"https://github.com/OpenMOSS/MOSS-TTS-Nano","revision":"dc75ef90620157bc73cd2950614c79b4eba3ee01","changes":["SoundFile/FFmpeg audio loading replaces torch/torchaudio", "Removed CLI defaults import; inference unchanged"]}'
)

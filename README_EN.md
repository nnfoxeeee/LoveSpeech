# Lovox

Local CPU neural speech synthesis with a persistent chat interface. Run `app/Lovox.exe` or the Windows shortcut; the launcher opens the local web application. The browser extension is optional. No Electron, cloud speech API, telemetry, Windows services or autorun entries.

**0.2.0 is a prerelease.** See [Russian documentation](README.md) and [verified status and limitations](DEVELOPMENT_STATUS.md).

The installer retains its compatible `LocalVoice-Setup-x64.exe` filename, application ID and `%LOCALAPPDATA%/LocalVoice` data location. It includes the unpacked extension, ZIP archive and local Developer Mode instructions. Basic WAV synthesis requires the pinned MOSS models; voice preparation and MP3/FLAC/OGG export require the separately installed optional FFmpeg component.

SQLite stores chats, messages and generation snapshots. Audio is stored under `data/chats/<UUID>/audio/<generation UUID>`. Legacy history migrates into a dedicated chat. Deletion removes owned media with a durable retry journal for locked Windows files, preserving shared voices and models. Stored audio replays without loading the model.

The MV3 extension offers temporary site playback, article reading and one-time transfers to new/existing chats. Its movable player can save the same generation into a chat without synthesis. Closing stops playback; collapsing keeps it running.

Leased HTTP/WebSocket sessions govern the backend lifecycle. Inference uses a separate CPU process. The backend exits three seconds after the final session ends; vanished clients expire after 30 seconds.

GitHub update downloads require an embedded Ed25519 trust root and signed manifest, verify SHA-256 and use a separate transactional updater. First upgrades from 0.1.x require the installer. Unpacked extensions currently require a normal browser reload after files change; complete public two-version update acceptance remains outstanding.

Development requires Python 3.12 x64 and Node.js 22.16+. Install `requirements.lock`, build `frontend` and `extension`, then run `python -m backend.app.launcher`. Tests include pytest, Ruff, mypy, TypeScript builds, real model smoke tests and frozen EXE/browser checks. User data, models and signing keys are excluded from source control.

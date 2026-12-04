# LocalVoice

A local CPU speech studio built around the official MOSS-TTS-Nano ONNX runtime, FastAPI, Vue 3 and a Chromium Manifest V3 extension.

Version 0.1.1 is under development. See [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) for verified functionality and remaining release blockers. No cloud speech API, accounts, telemetry, Windows services or autorun entries are used.

The native host starts the backend only on explicit user action. Models load lazily in an isolated inference process. Leased sessions expire after 30 seconds without heartbeats; the backend exits 3 seconds after the final session ends. Cancelling inference terminates its process.

For source development use Python 3.12 x64 and Node.js 22.16 or later. Install `requirements.lock`, run `npm ci && npm run build` in `frontend` and `extension`, download pinned weights with `scripts/models.py download`, then run `scripts/open_studio.py`.

The EXE installer includes the ready-to-load extension folder and its ZIP archive, registers the native host and automatically opens a local setup guide after a normal installation. The guide displays the actual installed folder path and copy buttons. Enable Developer Mode in the browser and load that folder; no separate extension download or ZIP extraction is needed. A Start Menu shortcut reopens the guide. Silent installations do not launch the browser.

`scripts/build.ps1` produces the Windows portable package. Inno Setup sources are under `installer`. For portable use `LocalVoice.Register.exe` to register the native host, then open the included `install-extension.html` guide.

Studio features include text synthesis, voice sample recording/import, trimming and optional audio processing, voice profiles, queue/history, authenticated audio downloads, settings and diagnostics. Basic WAV synthesis works immediately after installing the models. Voice sample processing and MP3/FLAC/OGG export require the optional FFmpeg audio component: install it from the Models view, directly from the upstream distributor, with pinned SHA-256 verification. The FFmpeg executable is excluded from public LocalVoice installers and portable archives.

The standalone local-package updater verifies Ed25519 signatures and SHA-256, restricts extraction paths and transactionally replaces software components with rollback. One-click online installation and unpacked-extension reload are not yet accepted end to end.

Run `python -m pytest -q` for unit/integration/process tests and `scripts/smoke_model.py` for actual CPU synthesis. To test cloning, supply `--reference` with an authorized voice sample. Hardware recommendations are targets, not verified minimum requirements.

Application sources and MOSS components are Apache-2.0. Dependencies retain their own licenses. FFmpeg is a separate GPL-3.0-or-later executable; its distribution requires license/source compliance. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

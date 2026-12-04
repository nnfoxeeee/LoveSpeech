# Сторонние компоненты

Исходный код LocalVoice распространяется под Apache-2.0. Это не меняет лицензии включённых библиотек, моделей или отдельных исполняемых файлов.

| Компонент | Источник | Лицензия |
| --- | --- | --- |
| MOSS-TTS-Nano runtime | https://github.com/OpenMOSS/MOSS-TTS-Nano | Apache-2.0 |
| MOSS-TTS-Nano-100M-ONNX | https://huggingface.co/OpenMOSS-Team/MOSS-TTS-Nano-100M-ONNX | Apache-2.0 |
| MOSS-Audio-Tokenizer-Nano-ONNX | https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX | Apache-2.0 |
| ONNX Runtime | https://github.com/microsoft/onnxruntime | MIT |
| NumPy | https://numpy.org | BSD-3-Clause |
| SentencePiece | https://github.com/google/sentencepiece | Apache-2.0 |
| FastAPI / Uvicorn / Pydantic | Официальные проекты encode / fastapi / pydantic | MIT / BSD-3-Clause / MIT |
| SoundFile / libsndfile | https://github.com/bastibe/python-soundfile | BSD-3-Clause / LGPL-2.1-or-later |
| psutil | https://github.com/giampaolo/psutil | BSD-3-Clause |
| cryptography | https://github.com/pyca/cryptography | Apache-2.0 OR BSD-3-Clause |
| num2words | https://github.com/savoirfairelinux/num2words | LGPL-2.1-or-later |
| Vue / Pinia / Vite / TypeScript / esbuild | Соответствующие официальные npm-проекты | MIT |
| Lucide | https://lucide.dev | ISC |
| imageio-ffmpeg wrapper | https://github.com/imageio/imageio-ffmpeg | BSD-2-Clause |
| Отдельно скачиваемый FFmpeg 9.0.2 (Gyan build) | https://github.com/GyanD/codexffmpeg/releases/tag/9.0.2 | GPL-3.0-or-later |
| PyInstaller bootloader | https://pyinstaller.org | GPL с исключением для сгенерированных приложений |

Зафиксированный upstream MOSS: `dc75ef90620157bc73cd2950614c79b4eba3ee01`. Файлы инференса находятся в `vendor/moss`; оригинальная лицензия сохранена. Изменения: загрузка аудио через SoundFile/FFmpeg вместо torch/torchaudio и удаление зависимости от CLI defaults. Математические операции модели не переписывались. Reader изучен как архитектурный ориентир; его код в продукт не копировался.

Веса не включаются в приложение и скачиваются отдельно по `models.lock.json`. Не следует включать реальные пользовательские образцы в репозиторий.

FFmpeg запускается как отдельный процесс. Его бинарник из wheel imageio-ffmpeg сообщает `--enable-gpl --enable-version3`. В публичных артефактах LocalVoice этот бинарник удаляется при упаковке. Пользователь явно скачивает его напрямую у исходного поставщика Gyan. Закреплённые SHA-256 архива и EXE опубликованы в backend/app/audio_component.py; исходники основного FFmpeg соответствуют https://github.com/FFmpeg/FFmpeg/commit/946fcce07b. Самостоятельная передача этого стороннего бинарника в составе LocalVoice не производится. Для будущего включения FFmpeg в установщик потребуется полный комплект соответствующих исходников и notices.

Динамическая libsndfile 1.2.2 сохраняется отдельной заменяемой DLL; её лицензия LGPL-2.1-or-later и notices находятся в assets/licenses/soundfile. Исходники: https://github.com/libsndfile/libsndfile/tree/1.2.2. Подробные источники кодеков указаны в assets/licenses/soundfile/licensing_license_notes.md. Исходники SoundFile: https://github.com/bastibe/python-soundfile; исходники num2words 0.5.14: https://github.com/savoirfairelinux/num2words/tree/v0.5.14. Пользователь может заменять отдельные библиотеки в app/_internal; обфускация или запрет обратной разработки для отладки заменённых LGPL-компонентов не вводятся.

Полный перечень установленных Python-дистрибутивов и их metadata генерируется `scripts/licenses.py`. Записи без однозначной лицензии требуют ручной проверки сопровождающего. Этот файл не заменяет юридическую проверку релиза.

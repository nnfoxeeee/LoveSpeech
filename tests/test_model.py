"""Opt-in real inference acceptance test; missing assets are an explicit skip."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(
    os.environ.get("LOCALVOICE_TEST_MODEL") != "1", reason="Real model weights must be installed explicitly"
)
def test_real_russian_english_and_voice_clone():
    reference = os.environ.get("LOCALVOICE_TEST_REFERENCE")
    assert reference and Path(reference).is_file(), (
        "Set LOCALVOICE_TEST_REFERENCE to an authorized voice sample"
    )
    subprocess.run(
        [sys.executable, "scripts/smoke_model.py", "--reference", reference], check=True, timeout=600
    )

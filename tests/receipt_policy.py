"""Run the direct-transaction receipt policy regression on a fresh dataset."""
from pathlib import Path
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory() as directory:
    subprocess.run([sys.argv[1], str(Path(directory) / "dataset")], check=True, timeout=20)

"""Run the Java SDK against writable and read-only v1 endpoints on a fresh dataset."""
from pathlib import Path
import subprocess
import sys
import tempfile

from http_service import serving

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))


def run(binary):
    with tempfile.TemporaryDirectory() as temp:
        dataset = Path(temp) / "db"
        subprocess.run([binary, "dataset-create", dataset], check=True)
        with (serving(binary, dataset, True, dataset=True) as writer,
              serving(binary, dataset, False, dataset=True) as reader,
              serving(binary, dataset, False, dataset=True, dataset_disk_reads=True) as disk_reader):
            subprocess.run(["mvn", "-B", "-f", str(ROOT / "sdk/java/pom.xml"),
                            f"-Dtriplebit.writable={writer}", f"-Dtriplebit.readonly={reader}",
                            f"-Dtriplebit.diskReadonly={disk_reader}", "package"], check=True)


if __name__ == "__main__":
    run(str(Path(sys.argv[1]).resolve()))

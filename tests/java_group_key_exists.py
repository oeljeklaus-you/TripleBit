"""Actual installed Java SDK GROUP key EXISTS query and explicit read scope."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

from http_service import serving

ROOT = Path(__file__).resolve().parents[1]


def check(binary, classpath):
    with TemporaryDirectory(prefix="triplebit-java-group-key-") as temp:
        dataset = Path(temp) / "catalog"
        subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)
        subprocess.run([binary, "dataset-update", dataset, "-"], input=b"""CREATE GRAPH <urn:empty>;
            INSERT DATA { GRAPH <urn:ship> {
                <urn:o1> <urn:step1> <urn:s1> .
                <urn:o1> <urn:step1> <urn:s2> .
                <urn:s1> <urn:step2> <urn:c> .
                <urn:s2> <urn:step2> <urn:c> .
                <urn:c> <urn:step3> <urn:done> .
            } }""", check=True, timeout=15)
        with serving(binary, dataset, False, dataset=True, dataset_disk_reads=True) as url:
            subprocess.run(["java", "-cp", classpath,
                str(ROOT / "sdk/java/src/test/fixtures/InstalledGroupKeyExists.java"), url],
                check=True, timeout=60)

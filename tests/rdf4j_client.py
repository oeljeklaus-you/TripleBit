"""Run the stock RDF4J SPARQLRepository client against a managed HTTP dataset."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def exercise(binary, classpath_file):
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        dataset = directory / "dataset"
        classes = directory / "classes"
        classes.mkdir()
        subprocess.run([binary, "dataset-create", dataset], check=True)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "python"), os.environ.get("PYTHONPATH", "")]))
        server = subprocess.Popen(
            [sys.executable, "-m", "triplebit_http.server", dataset, "--dataset", "--allow-update",
             "--binary", binary], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            endpoint = server.stdout.readline().strip()
            if not endpoint:
                raise RuntimeError("HTTP service did not publish an endpoint: " + server.stderr.read())
            classpath = Path(classpath_file).read_text().strip()
            if not classpath:
                raise RuntimeError("RDF4J classpath is empty")
            source = ROOT / "tests" / "TripleBitRdf4j.java"
            subprocess.run(["javac", "-cp", classpath, "-d", classes, source], check=True)
            separator = ";" if os.name == "nt" else ":"
            subprocess.run(["java", "-cp", classpath + separator + str(classes),
                            "TripleBitRdf4j", endpoint + "/v1/sparql"], check=True)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    exercise(str(Path(sys.argv[1]).resolve()), str(Path(sys.argv[2]).resolve()))

"""Exercise the checksum-pinned release dependency cache without network access."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def exercise(work):
    helper = work / "prepare_release_v0130_java_deps.sh"
    shutil.copyfile(HERE / helper.name, helper)
    names = [f"jackson-{part}-2.17.2.jar" for part in ("annotations", "core", "databind")]
    payloads = {name: f"synthetic dependency fixture: {name}".encode() for name in names}
    (work / "release-v0130-jackson.sha256").write_text("".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in payloads.items()))
    upstream = work / "upstream"
    upstream.mkdir()
    for name, data in payloads.items():
        (upstream / name).write_bytes(data)
    commands = work / "bin"
    commands.mkdir()
    curl = commands / "curl"
    curl.write_text("""#!/usr/bin/env python3
import os, pathlib, sys
args = sys.argv[1:]
url = next(a for a in args if a.startswith("https://"))
name = url.rsplit("/", 1)[-1]
dep = name.removesuffix("-2.17.2.jar")
assert url == f"https://repo.maven.apache.org/maven2/com/fasterxml/jackson/core/{dep}/2.17.2/{name}"
assert args[args.index("--proto")+1] == "=https"
assert args[args.index("--proto-redir")+1] == "=https"
with open(os.environ["CURL_LOG"],"a") as log:
    log.write(name+"\\n")
pathlib.Path(args[args.index("-o")+1]).write_bytes((pathlib.Path(os.environ["UPSTREAM"]) / name).read_bytes())
""")
    curl.chmod(0o755)
    dest, m2, log = work / "cache", work / "m2", work / "download.log"
    log.touch()
    env = dict(os.environ, PATH=str(commands)+os.pathsep+os.environ["PATH"],
               MAVEN_REPOSITORY_LOCAL=str(m2), CURL_LOG=str(log), UPSTREAM=str(upstream))
    def call(code=0):
        p = subprocess.run(["bash", helper, dest], capture_output=True, text=True, env=env, timeout=20)
        assert p.returncode == code, (p.returncode,p.stdout,p.stderr)
        return p
    def verify():
        assert {p.name: p.read_bytes() for p in dest.iterdir()} == payloads
    # Cold official fetch, then exact cache reuse without any network.
    call()
    verify()
    assert log.read_text().splitlines() == names
    log.write_text("")
    call()
    verify()
    assert not log.read_text()
    (dest / "unreviewed.jar").write_bytes(b"not in manifest")
    assert "Unexpected release dependency directory contents" in call(1).stderr
    (dest / "unreviewed.jar").unlink()
    # A damaged or missing cached artifact can be recovered from the local
    # Maven repository only if the exact pinned bytes also match.
    name = names[0]
    (dest / name).write_bytes(b"damaged cache")
    local = m2 / f"com/fasterxml/jackson/core/{name.removesuffix('-2.17.2.jar')}/2.17.2/{name}"
    local.parent.mkdir(parents=True)
    local.write_bytes(payloads[name])
    call()
    verify()
    assert not log.read_text()
    # Damaged Maven + missing cache falls back to verified official bytes.
    (dest / name).unlink()
    local.write_bytes(b"damaged Maven")
    call()
    verify()
    assert log.read_text().splitlines() == [name]
    log.write_text("")
    # Wrong bytes from upstream must fail, and never reach the final cache.
    (dest / name).unlink()
    (upstream / name).write_bytes(b"bad upstream")
    failure = call(1)
    assert "Checksum verification failed" in failure.stderr
    assert not (dest / name).exists()
    assert all(not p.name.startswith(".") for p in dest.iterdir())
    print("Release dependency cache verifies exact cached, Maven and official bytes; rejects corrupt candidate downloads.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="triplebit-release-cache-") as tmp:
        exercise(Path(tmp))

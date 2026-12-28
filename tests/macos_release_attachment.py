"""No-network fake release/asset fixtures for the optional attachment gate."""
from copy import deepcopy
import hashlib
import io
import json
import subprocess
import tempfile
from urllib.error import HTTPError
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from attach_macos_release import GitHub, attach, live_source, local_candidate, validate_inputs
from macos_release import (artifact_names, DOCS, NOTICES, PCRE2_VERSION, PCRE2_SOURCE_SHA256,
                           PACKAGER_FILES, packager_provenance, sha256)
from release_assets import names_for, SUMS
from release import archive, add_doctor_files, finalize_manifest, DOCTOR_SOURCES
from select_macos_release import push_tag, select

REPO, TAG, SOURCE, PACKAGER = "example/TripleBit", "v0.14.0", "a" * 40, "b" * 40
NAME, SUMFILE, _ = artifact_names(TAG[1:], "arm64")
PAYLOAD = b"fake qualified archive, fixture only"
DESIRED = {NAME: PAYLOAD, SUMFILE: (hashlib.sha256(PAYLOAD).hexdigest() + f"  {NAME}\n").encode()}


def digest(value):
    return "sha256:" + hashlib.sha256(value).hexdigest()


def refuse(action, expected):
    try:
        action()
    except ValueError as error:
        assert expected in str(error), error
    else:
        raise AssertionError(f"expected {expected}")


class Fake:
    def __init__(self):
        standard, preview = names_for(TAG[1:])
        self.contents = {n: ("existing Linux fixture: " + n).encode() for n in standard + preview}
        self.contents[SUMS] = "".join(
            f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in self.contents.items()).encode()
        self.items = {name: self.meta(n + 1, name, data) for n, (name, data) in enumerate(self.contents.items())}
        self.repo = {"private": False, "visibility": "public", "full_name": REPO}
        self.ref = {"ref": f"refs/tags/{TAG}", "object": {"type": "commit", "sha": SOURCE}}
        self.annotated = {}
        self.info = {"id": 101, "tag_name": TAG, "draft": False, "prerelease": False,
                     "published_at": "2026-12-25T08:00:00Z"}
        self.uploads = []
        self.reads = []
        self.release_calls = 0
        self.race_at = None
        self.race = None
        self.fail_upload_at = None

    @staticmethod
    def meta(aid, name, data):
        return {"id": aid, "name": name, "size": len(data), "digest": digest(data), "state": "uploaded"}

    def repository(self):
        return deepcopy(self.repo)

    def tag_ref(self, tag):
        assert tag == TAG
        return deepcopy(self.ref)

    def tag_object(self, sha):
        return deepcopy(self.annotated[sha])

    def release(self, tag):
        assert tag == TAG
        self.release_calls += 1
        if self.release_calls == self.race_at:
            self.race()
        return {**deepcopy(self.info), "assets": deepcopy(list(self.items.values()))}

    def read_asset(self, asset):
        self.reads.append(asset["name"])
        assert asset["id"] == self.items[asset["name"]]["id"]
        return self.contents[asset["name"]]

    def insert(self, name, data):
        aid = max(a["id"] for a in self.items.values()) + 1
        self.items[name] = self.meta(aid, name, data)
        self.contents[name] = data

    def upload(self, rid, name, data):
        assert rid == self.info["id"] and name not in self.contents, "replacement attempt"
        self.uploads.append(name)
        if len(self.uploads) == self.fail_upload_at:
            raise ValueError("synthetic upload failed")
        self.insert(name, data)
        return deepcopy(self.items[name])

    def attach(self):
        return attach(self, REPO, TAG, SOURCE, DESIRED)


def select_cases():
    assert push_tag("ordinary message") is None
    assert push_tag("Mac-Release-Attach: not-a-tag") is None
    assert push_tag("title\n\nMac-Release-Attach: v01.14.0\n") is None
    assert push_tag("title\n\nMac-Release-Attach: v0.14.0\nMac-Release-Attach: v0.14.0\n") is None
    assert push_tag("title\n\nmac-release-attach: v0.14.0\n") is None
    assert push_tag("title\n\nMac-Release-Attach: v0.14.0\n") == TAG
    def forbidden(_):
        raise AssertionError("ordinary push must not touch GitHub")
    for message in ("ordinary message", "title\n\nMac-Release-Attach: bad\n",
                    "title\n\nMac-Release-Attach: v0.14.0\nMac-Release-Attach: v0.14.0\n"):
        result = select("push", message, "", "", False, "", PACKAGER, REPO, forbidden)
        assert result["qualify"] == result["attach"] == "false"
    preview = select("workflow_dispatch", "", "", "", False, "", PACKAGER, REPO, forbidden)
    assert preview["qualify"] == "true" and preview["attach"] == "false" and preview["product_ref"] == PACKAGER
    refuse(lambda: select("workflow_dispatch", "", "bad\nref", "", False, "", PACKAGER, REPO, forbidden), "product_ref")
    refuse(lambda: select("workflow_dispatch", "", "", TAG, False, "", PACKAGER, REPO, forbidden), "explicit")
    f = Fake()
    valid = select("push", "title\n\nMac-Release-Attach: v0.14.0\n", "", "", False, "", PACKAGER, REPO, lambda _: f)
    assert valid["qualify"] == valid["attach"] == "true" and valid["product_ref"] == SOURCE and valid["release_tag"] == TAG
    assert not f.uploads
    result = select("workflow_dispatch", "", SOURCE, TAG, True, "26.3", PACKAGER, REPO, lambda _: f)
    assert result["product_ref"] == SOURCE and result["deployment_target"] == "26.3"
    refuse(lambda: select("workflow_dispatch", "", PACKAGER, TAG, True, "", PACKAGER, REPO, lambda _: f), "differs")
    f.info["draft"] = True
    refuse(lambda: select("push", "title\n\nMac-Release-Attach: v0.14.0\n", "", "", False, "", PACKAGER, REPO, lambda _: f), "published")
    assert not f.uploads


def local_cases(root):
    repo = root / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "VERSION").write_text("0.14.0\n")
    for n in PACKAGER_FILES:
        p = repo / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(("fixture " + n).encode())
    subprocess.run(["git", "add", "VERSION", *PACKAGER_FILES], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                    "commit", "-qm", "product and packager"], cwd=repo, check=True)
    product = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=repo, text=True).strip()
    subprocess.run(["git", "tag", TAG, product], cwd=repo, check=True)
    packager = packager_provenance(repo)
    _, _, wheel = artifact_names(TAG[1:], "arm64")
    payload = {n: (n.encode(), 0o644) for n in DOCS + NOTICES + (wheel,)}
    payload["bin/triplebit"] = (b"not a real binary, fixture only", 0o755)
    manifest = {"source": product, "source_tree": tree, **packager, "version": TAG[1:],
                "api_major": 1, "target": "macos-arm64", "pcre2": PCRE2_VERSION,
                "pcre2_source_sha256": PCRE2_SOURCE_SHA256,
                "binary_sha256": hashlib.sha256(payload["bin/triplebit"][0]).hexdigest(),
                "wheel_sha256": hashlib.sha256(payload[wheel][0]).hexdigest(),
                "unicode_license_sha256": hashlib.sha256(payload[NOTICES[0]][0]).hexdigest(),
                "pcre2_license_sha256": hashlib.sha256(payload[NOTICES[1]][0]).hexdigest()}
    payload["manifest.json"] = (json.dumps(manifest).encode(), 0o644)
    artifact_dir = root / "artifacts"
    artifact_dir.mkdir()
    bundle = artifact_dir / NAME
    sums = artifact_dir / SUMFILE
    archive(bundle, payload, 1234567890)
    sums.write_text(f"{sha256(bundle)}  {NAME}\n")
    got = local_candidate(repo, artifact_dir, TAG, product, product)
    assert got == {NAME: bundle.read_bytes(), SUMFILE: sums.read_bytes()}
    refuse(lambda: local_candidate(repo, artifact_dir, TAG, "a" * 40, product), "local release tag")
    refuse(lambda: local_candidate(repo, artifact_dir, TAG, product, "b" * 40), "packager")
    extra = artifact_dir / "extra"
    extra.write_bytes(b"surprise")
    refuse(lambda: local_candidate(repo, artifact_dir, TAG, product, product), "inventory")
    extra.unlink()
    (repo / PACKAGER_FILES[0]).write_bytes(b"dirty packager")
    refuse(lambda: local_candidate(repo, artifact_dir, TAG, product, product), "recorded Git revision")
    # A different synthetic tag contains the complete doctor source pair.
    # The historical synthetic tag and archives above remain byte-for-byte unchanged.
    (repo / PACKAGER_FILES[0]).write_bytes(("fixture " + PACKAGER_FILES[0]).encode())
    (repo / "VERSION").write_text("0.14.1\n")
    for ref in DOCTOR_SOURCES.values():
        path = repo / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(("fixture doctor " + ref).encode())
    subprocess.run(["git","add","VERSION",*DOCTOR_SOURCES.values()],cwd=repo,check=True)
    subprocess.run(["git","-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                    "commit","-qm","doctor-enabled product"],cwd=repo,check=True)
    new_ref=subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True).strip()
    new_tree=subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=repo,text=True).strip()
    new_tag="v0.14.1"
    subprocess.run(["git","tag",new_tag,new_ref],cwd=repo,check=True)
    new_name,new_sum,new_wheel=artifact_names(new_tag[1:],"arm64")
    new_payload=dict(payload)
    del new_payload[wheel]
    new_payload[new_wheel]=(b"new synthetic wheel",0o644)
    new_manifest=dict(manifest,source=new_ref,source_tree=new_tree,version=new_tag[1:],
                      wheel_sha256=hashlib.sha256(new_payload[new_wheel][0]).hexdigest(),
                      **packager_provenance(repo))
    add_doctor_files(repo,new_payload,new_manifest)
    finalize_manifest(new_payload,new_manifest)
    folder=root/"doctor-artifacts";folder.mkdir()
    archive(folder/new_name,new_payload,1234567890)
    (folder/new_sum).write_text(f"{sha256(folder/new_name)}  {new_name}\n")
    new_got=local_candidate(repo,folder,new_tag,new_ref,new_ref)
    assert new_got=={new_name:(folder/new_name).read_bytes(),new_sum:(folder/new_sum).read_bytes()}
    changed={**new_payload,"bin/triplebit-doctor.py":(b"tampered",0o644)}
    archive(folder/new_name,changed,1234567890)
    (folder/new_sum).write_text(f"{sha256(folder/new_name)}  {new_name}\n")
    refuse(lambda:local_candidate(repo,folder,new_tag,new_ref,new_ref), "exact product source")
    assert got=={NAME:bundle.read_bytes(),SUMFILE:sums.read_bytes()}



class FakeOpen:
    """No transport: test headers and allowed CDN redirection via fake responses."""
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, req, timeout):
        self.requests.append(req)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return io.BytesIO(response)


def transport_cases():
    api = GitHub(REPO, "fake-test-token")
    url = "https://api.github.com/repos/example/TripleBit/releases/assets/7"
    cdn = "https://release-assets.githubusercontent.com/test?sig=fixture"
    api.opener = FakeOpen([HTTPError(url, 302, "redirect", {"Location": cdn}, io.BytesIO()), b"data"])
    assert api.read_asset({"id": 7, "size": 4}) == b"data"
    assert api.opener.requests[0].get_header("Authorization") == "Bearer fake-test-token"
    assert api.opener.requests[1].get_header("Authorization") is None
    api.opener = FakeOpen([HTTPError(url, 302, "redirect", {"Location": "https://attacker.invalid/path"},
                                         io.BytesIO())])
    refuse(lambda: api.read_asset({"id": 7, "size": 4}), "redirect")
    assert len(api.opener.requests) == 1
    api.opener = FakeOpen([json.dumps({"name": NAME}).encode()])
    assert api.upload(101, NAME, PAYLOAD)["name"] == NAME
    req = api.opener.requests[0]
    assert req.get_method() == "POST" and req.full_url.startswith(
        "https://uploads.github.com/repos/example/TripleBit/releases/101/assets?name=")
    assert req.data == PAYLOAD and req.get_header("Authorization") == "Bearer fake-test-token"


def main():
    select_cases()
    transport_cases()
    with tempfile.TemporaryDirectory() as work:
        local_cases(Path(work))
    validate_inputs(REPO, TAG, SOURCE, PACKAGER)
    for tag in ("v01.14.0", "0.14.0", "v0.14.0-rc", "v0.14.0\n", "v1.2.3/../x"):
        refuse(lambda: validate_inputs(REPO, tag, SOURCE, PACKAGER), "strict")
    refuse(lambda: validate_inputs("example/x?y", TAG, SOURCE, PACKAGER), "repository")
    refuse(lambda: validate_inputs(REPO, TAG, "abc", PACKAGER), "full Git")
    # All requests stay within the exact API/CDN domains.
    assert GitHub.allowed("https://api.github.com/repos/x/y", ("api.github.com",))
    for url in ("http://api.github.com/x", "https://api.github.com.attacker.invalid",
                "https://api.github.com@attacker.invalid", "https://api.github.com:444/x"):
        assert not GitHub.allowed(url, ("api.github.com",))
    f = Fake()
    before = deepcopy(f.contents)
    assert f.attach() == "attached" and f.uploads == [NAME, SUMFILE]
    assert f.contents == {**before, **DESIRED} and f.contents[SUMS] == before[SUMS]
    f.uploads.clear()
    f.reads.clear()
    assert f.attach() == "already-attached" and not f.uploads
    assert NAME in f.reads and SUMFILE in f.reads and SUMS in f.reads
    for field, val in (("draft", True), ("prerelease", True), ("published_at", None)):
        f = Fake()
        f.info[field] = val
        refuse(f.attach, "published")
        assert not f.uploads
    f = Fake()
    f.repo["visibility"] = "private"
    refuse(f.attach, "public")
    assert not f.uploads
    f = Fake()
    f.ref["object"]["sha"] = "c" * 40
    refuse(f.attach, "differs")
    assert not f.uploads
    f = Fake()
    annotated = "d" * 40
    f.ref["object"] = {"type": "tag", "sha": annotated}
    f.annotated[annotated] = {"sha": annotated, "object": {"type": "commit", "sha": SOURCE}}
    assert live_source(f, TAG) == SOURCE
    f.annotated[annotated]["object"] = f.ref["object"]
    refuse(f.attach, "cyclic")
    assert not f.uploads
    f = Fake()
    del f.items[SUMS]
    refuse(f.attach, "Linux release inventory")
    assert not f.uploads
    f = Fake()
    f.insert(NAME, b"wrong archive")
    refuse(f.attach, "conflicts")
    assert not f.uploads
    f = Fake()
    f.insert(NAME, DESIRED[NAME])
    refuse(f.attach, "partial")
    assert not f.uploads
    f = Fake()
    for n, data in DESIRED.items():
        f.insert(n, data)
    f.contents[SUMFILE] = b"x" * len(DESIRED[SUMFILE])
    refuse(f.attach, "digest")
    assert not f.uploads
    f = Fake()
    f.race_at = 2
    f.race = lambda: f.info.update(id=102)
    refuse(f.attach, "release ID changed")
    assert not f.uploads
    f = Fake()
    f.race_at = 2
    f.race = lambda: f.insert(NAME, DESIRED[NAME])
    refuse(f.attach, "asset set changed")
    assert not f.uploads
    f = Fake()
    f.race_at = 2
    f.race = lambda: f.contents.update({SUMS: b"x" * len(f.contents[SUMS])})
    refuse(f.attach, "digest")
    assert not f.uploads
    f = Fake()
    prior = deepcopy(f.contents)
    prior_meta = deepcopy(f.items)
    f.fail_upload_at = 2
    try:
        f.attach()
    except ValueError as error:
        assert "synthetic upload failed" in str(error)
        assert "partial Mac attachment verified" in str(error)
        assert "prior Linux and other assets verified unchanged" in str(error)
        assert "no deletion or automatic mutation retry" in str(error)
    else:
        raise AssertionError("second upload failure accepted")
    assert f.uploads == [NAME, SUMFILE] and NAME in f.contents and SUMFILE not in f.contents
    assert {n: v for n, v in f.contents.items() if n != NAME} == prior
    assert {n: a for n, a in f.items.items() if n != NAME} == prior_meta
    f.uploads.clear()
    refuse(f.attach, "partial")
    assert not f.uploads and {n: v for n, v in f.contents.items() if n != NAME} == prior
    print("Mac attachment fake tests passed: exact stable public tag, annotated tag, file integrity, "
          "immutable Linux assets, idempotent readback, conflict/partial/race refusal")


if __name__ == "__main__":
    main()

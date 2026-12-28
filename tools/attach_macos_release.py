"""Attach a qualified Mac archive to an existing release, never change the release/tag."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from macos_release import artifact_names, check_archive, packager_provenance, sha256, source_notice_digests, doctor_source_digests
from release_assets import names_for, SUMS

SHA = re.compile(r"[0-9a-f]{40}")
TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
MAX_ASSET = 128 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024


def validate_inputs(repo, tag, source, packager):
    if not REPO.fullmatch(repo) or any(part in (".", "..") for part in repo.split("/")):
        raise ValueError("invalid repository")
    if not TAG.fullmatch(tag):
        raise ValueError("attachment requires a strict vMAJOR.MINOR.PATCH tag")
    if not SHA.fullmatch(source) or not SHA.fullmatch(packager):
        raise ValueError("expected exact full Git source and packager IDs")


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def local_candidate(repo, artifacts, tag, source, packager):
    if git(repo, "rev-parse", "--verify", "HEAD^{commit}") != packager:
        raise ValueError("checkout does not match the qualifying packager")
    if git(repo, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}") != source:
        raise ValueError("local release tag does not resolve to qualified source")
    tree = git(repo, "rev-parse", "--verify", f"{source}^{{tree}}")
    version = git(repo, "show", f"{source}:VERSION")
    if version != tag[1:]:
        raise ValueError("release tag differs from product VERSION")
    provenance = packager_provenance(repo)
    name, sums, _ = artifact_names(version, "arm64")
    paths = {f.name: f for f in artifacts.iterdir()}
    if artifacts.is_symlink() or set(paths) != {name, sums} or any(
            p.is_symlink() or not p.is_file() or not 0 < p.stat().st_size <= MAX_ASSET
            for p in paths.values()):
        raise ValueError("unexpected Mac attachment inventory")
    # Check an immutable snapshot of precisely the bytes later submitted.
    # Do not reopen mutable local paths after validation.
    desired = {n: p.read_bytes() for n, p in paths.items()}
    with tempfile.TemporaryDirectory(prefix="macos-attachment-check-") as work:
        root = Path(work)
        for n, data in desired.items():
            if not 0 < len(data) <= MAX_ASSET:
                raise ValueError("Mac attachment exceeds limit")
            (root / n).write_bytes(data)
        check_archive(root / name, root / sums, source, version, "arm64", root / "unpacked",
                      source_tree=tree, packager=provenance,
                      project_notices=source_notice_digests(repo, source),
                      doctor_sources=doctor_source_digests(repo, source))
    return desired


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHub:
    """Minimal HTTPS client: bearer only to API/upload hosts, no mutations except POST asset."""
    def __init__(self, repo, token):
        if not REPO.fullmatch(repo) or not token or not token.strip():
            raise ValueError("repository and GitHub token required")
        self.repo = repo
        self.token = token
        self.api = f"https://api.github.com/repos/{repo}"
        self.opener = build_opener(ProxyHandler({}), NoRedirect)

    @staticmethod
    def allowed(url, hosts):
        parsed = urlsplit(url)
        return (parsed.scheme == "https" and parsed.netloc in hosts
                and parsed.username is None and parsed.password is None and not parsed.fragment)

    def request(self, url, *, token=True, method="GET", accept="application/vnd.github+json",
                data=None, content_type=None):
        hosts = ("api.github.com", "uploads.github.com") if token else (
            "objects.githubusercontent.com", "release-assets.githubusercontent.com")
        if not self.allowed(url, hosts):
            raise ValueError("refused non-GitHub request destination")
        headers = {"Accept": accept, "User-Agent": "TripleBit-macos-release-attachment"}
        if token:
            headers.update({"Authorization": "Bearer " + self.token,
                            "X-GitHub-Api-Version": "2022-11-28"})
        if content_type:
            headers["Content-Type"] = content_type
        return self.opener.open(Request(url, data=data, method=method, headers=headers), timeout=90)

    def json(self, url, **kwargs):
        try:
            with self.request(url, **kwargs) as response:
                raw = response.read(MAX_JSON + 1)
        except (HTTPError, URLError) as error:
            # No response bodies, bearer token, or redirected signed URLs in logs.
            raise ValueError(f"GitHub API request failed ({getattr(error, 'code', 'network')}); "
                             "no automatic mutation retry") from None
        if len(raw) > MAX_JSON:
            raise ValueError("GitHub metadata exceeds limit")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("expected GitHub metadata object")
        return result

    def repository(self):
        return self.json(self.api)

    def release(self, tag):
        return self.json(f"{self.api}/releases/tags/{tag}")

    def tag_ref(self, tag):
        return self.json(f"{self.api}/git/ref/tags/{tag}")

    def tag_object(self, sha):
        if not SHA.fullmatch(sha):
            raise ValueError("invalid annotated tag object")
        return self.json(f"{self.api}/git/tags/{sha}")

    def read_asset(self, asset):
        url = f"{self.api}/releases/assets/{asset['id']}"
        # REST GET either streams bytes or redirects to GitHub's asset CDN.
        # Explicitly remove authorization before following a CDN redirect.
        for hop in range(4):
            try:
                with self.request(url, token=(hop == 0), accept="application/octet-stream") as response:
                    data = response.read(asset["size"] + 1)
                    if len(data) != asset["size"]:
                        raise ValueError("release asset byte count changed")
                    return data
            except HTTPError as error:
                redirected = error.headers.get("Location")
                error.close()
                if error.code not in (301, 302, 303, 307, 308) or not redirected:
                    raise ValueError(f"release asset readback failed ({error.code})") from None
                url = redirected
                if not self.allowed(url, ("objects.githubusercontent.com", "release-assets.githubusercontent.com")):
                    raise ValueError("refused release asset redirect") from None
            except URLError:
                raise ValueError("release asset readback network failure") from None
        raise ValueError("release asset redirect limit exceeded")

    def upload(self, release_id, name, data):
        # The caller validates the exact release ID/name and rechecks the
        # public tag before upload. POST never replaces an existing asset.
        query = urlencode({"name": name})
        return self.json(f"https://uploads.github.com/repos/{self.repo}/releases/{release_id}/assets?{query}",
                         method="POST", content_type="application/octet-stream", data=data)


def live_source(client, tag):
    record = client.tag_ref(tag)
    if record.get("ref") != f"refs/tags/{tag}" or not isinstance(record.get("object"), dict):
        raise ValueError("unexpected release tag ref")
    obj = record["object"]
    seen = set()
    for _ in range(8):
        sha, kind = obj.get("sha"), obj.get("type")
        if not isinstance(sha, str) or not SHA.fullmatch(sha) or sha in seen:
            raise ValueError("invalid or cyclic release tag")
        if kind == "commit":
            return sha
        if kind != "tag":
            raise ValueError("release tag does not target a commit")
        seen.add(sha)
        annotated = client.tag_object(sha)
        if annotated.get("sha") != sha or not isinstance(annotated.get("object"), dict):
            raise ValueError("invalid annotated release tag")
        obj = annotated["object"]
    raise ValueError("release tag dereference limit exceeded")


def live_release(client, repo, tag, source):
    info = client.repository()
    if (info.get("private") is not False or info.get("visibility") != "public"
            or str(info.get("full_name", "")).casefold() != repo.casefold()):
        raise ValueError("attachment requires the exact public repository")
    if live_source(client, tag) != source:
        raise ValueError("live release tag differs from qualified product SHA")
    release = client.release(tag)
    rid = release.get("id")
    if (type(rid) is not int or rid <= 0 or release.get("tag_name") != tag
            or release.get("draft") is not False or release.get("prerelease") is not False
            or not isinstance(release.get("published_at"), str) or not release["published_at"]):
        raise ValueError("release is not an existing published non-draft stable tag")
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError("missing release inventory")
    inventory = {}
    ids = set()
    for asset in assets:
        if not isinstance(asset, dict):
            raise ValueError("invalid release asset")
        aid, name, size, digest = (asset.get(k) for k in ("id", "name", "size", "digest"))
        if (type(aid) is not int or aid <= 0 or aid in ids or not isinstance(name, str)
                or not name or name in inventory or type(size) is not int or size < 0
                or asset.get("state") != "uploaded"
                or (digest is not None and (not isinstance(digest, str) or not DIGEST.fullmatch(digest)))):
            raise ValueError("release has incomplete, malformed or duplicate assets")
        ids.add(aid)
        inventory[name] = {"id": aid, "name": name, "size": size, "digest": digest}
    return rid, inventory


def read_exact(client, asset, expected=None):
    if not 0 < asset["size"] <= MAX_ASSET:
        raise ValueError("asset readback exceeds limit")
    if expected is not None and len(expected) != asset["size"]:
        raise ValueError(f"existing asset conflicts: {asset['name']}")
    data = client.read_asset(asset)
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    if len(data) != asset["size"] or asset["digest"] not in (None, digest):
        raise ValueError(f"release asset digest/size mismatch: {asset['name']}")
    if expected is not None and data != expected:
        raise ValueError(f"existing asset conflicts: {asset['name']}")
    return data


def attach(client, repo, tag, source, desired):
    """Caller has verified these exact bytes. Fail closed on partial sets."""
    name, sums, _ = artifact_names(tag[1:], "arm64")
    if set(desired) != {name, sums} or any(type(v) is not bytes or not 0 < len(v) <= MAX_ASSET
                                           for v in desired.values()):
        raise ValueError("invalid local attachment set")
    desired = dict(desired)
    if desired[sums] != (hashlib.sha256(desired[name]).hexdigest() + f"  {name}\n").encode("ascii"):
        raise ValueError("local archive changed after qualification check")
    rid, initial = live_release(client, repo, tag, source)
    # This is a supplemental publication only, never a replacement for the
    # existing release publisher's five artifacts + Linux SHA256SUMS.
    standard, preview = names_for(tag[1:])
    linux_names = set(standard + preview) | {SUMS}
    if not linux_names <= set(initial):
        raise ValueError("existing Linux release inventory is incomplete")
    linux_before = read_exact(client, initial[SUMS])
    linux_list = {}
    for line in linux_before.decode("ascii").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_.-]+)", line)
        if not match or match[2] in linux_list:
            raise ValueError("unexpected existing Linux checksum list")
        linux_list[match[2]] = "sha256:" + match[1]
    if set(linux_list) != linux_names - {SUMS} or any(
            initial[n]["digest"] not in (None, digest) for n, digest in linux_list.items()):
        raise ValueError("existing Linux checksum list differs from release")
    preserved = {n: asset for n, asset in initial.items() if n not in desired}
    existing = set(initial) & set(desired)

    def checked_inventory(expected_targets):
        current_id, current = live_release(client, repo, tag, source)
        if current_id != rid:
            raise ValueError("release ID changed during attachment")
        if {n: a for n, a in current.items() if n not in desired} != preserved:
            raise ValueError("other release assets changed during attachment")
        if set(current) & set(desired) != expected_targets:
            raise ValueError("Mac release asset set changed during attachment")
        for n in expected_targets:
            read_exact(client, current[n], desired[n])
        read_exact(client, current[SUMS], linux_before)
        return current

    for n in existing:
        read_exact(client, initial[n], desired[n])
    if existing:
        if existing != set(desired):
            raise ValueError("partial Mac attachment already exists; stop without changing assets")
        checked_inventory(existing)
        print(f"{tag}: both existing Mac assets are byte-exact; no changes")
        return "already-attached"

    published = set()
    try:
        for n in (name, sums):
            checked_inventory(published)
            new = client.upload(rid, n, desired[n])
            if (new.get("name") != n or new.get("state") != "uploaded"
                    or type(new.get("id")) is not int or new["id"] <= 0
                    or new.get("size") != len(desired[n])
                    or new.get("digest") not in (None, "sha256:" + hashlib.sha256(desired[n]).hexdigest())):
                raise ValueError("upload acknowledgement does not match requested asset")
            next_set = published | {n}
            inventory = checked_inventory(next_set)
            if inventory[n]["id"] != new["id"]:
                raise ValueError("uploaded asset ID changed during attachment")
            published = next_set
    except (ValueError, OSError) as error:
        # An interrupted POST can be committed, rejected, or unknown.
        # Diagnose only through fresh readback; never remove a starter or
        # already accepted asset, and never automatically retry a mutation.
        try:
            current_id, current = live_release(client, repo, tag, source)
            if current_id != rid or {n: a for n, a in current.items() if n not in desired} != preserved:
                raise ValueError("release identity or prior asset inventory changed")
            read_exact(client, current[SUMS], linux_before)
            observed = set(current) & set(desired)
            for n in observed:
                read_exact(client, current[n], desired[n])
            if observed == set(desired):
                state = "both Mac assets byte-exact after interruption"
            elif observed:
                state = "partial Mac attachment verified"
            else:
                state = "no Mac assets observed after interruption"
            detail = state + "; prior Linux and other assets verified unchanged"
        except (ValueError, OSError):
            detail = ("remote outcome could not be independently verified; "
                      f"{len(published)} Mac asset(s) had passed readback before interruption")
        raise ValueError(f"{error}; {detail}; no deletion or automatic mutation retry") from None
    print(f"{tag}: attached native Mac archive and independent checksum; all readback verified")
    return "attached"


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--release-tag", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--packager", required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args()
    try:
        validate_inputs(args.repo, args.release_tag, args.source, args.packager)
        desired = local_candidate(Path(__file__).resolve().parents[1], args.artifacts,
                                  args.release_tag, args.source, args.packager)
        client = GitHub(args.repo, os.environ.get("GH_TOKEN", ""))
        attach(client, args.repo, args.release_tag, args.source, desired)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Mac release attachment refused: {error}\n")


if __name__ == "__main__":
    main()

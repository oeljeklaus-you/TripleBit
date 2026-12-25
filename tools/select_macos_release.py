"""Select optional Mac qualification without giving ordinary pushes write access."""
import os
from pathlib import Path
import re
import subprocess

from attach_macos_release import GitHub, REPO, SHA, TAG, live_release, live_source
from release_assets import SUMS, names_for

FALSE = {"qualify": "false", "attach": "false", "product_ref": "", "release_tag": "", "deployment_target": ""}


def push_tag(message):
    parsed = subprocess.check_output(["git", "interpret-trailers", "--parse"], input=message, text=True)
    trailers = [row for row in parsed.splitlines()
                if row.partition(":")[0].strip().casefold() == "mac-release-attach"]
    if len(trailers) != 1:
        return None
    key, _, value = trailers[0].partition(":")
    tag = value.strip()
    return tag if key == "Mac-Release-Attach" and TAG.fullmatch(tag) else None


def ref_matches(product_ref, tag, source):
    return not product_ref or product_ref in (tag, f"refs/tags/{tag}", source)


def select(event, message, product_ref, release_tag, attach, target, workflow_sha, repo, make_client):
    if not SHA.fullmatch(workflow_sha) or not REPO.fullmatch(repo):
        raise ValueError("invalid workflow repository or commit")
    if event == "push":
        tag = push_tag(message)
        if tag is None:
            return FALSE.copy()
        product_ref, release_tag, attach, target = "", tag, True, ""
    elif event == "workflow_dispatch":
        if type(attach) is not bool or (target and not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", target)):
            raise ValueError("invalid manual workflow inputs")
        if product_ref and not (SHA.fullmatch(product_ref) or TAG.fullmatch(product_ref)
                                or (product_ref.startswith("refs/tags/") and TAG.fullmatch(product_ref[10:]))):
            raise ValueError("product_ref must be a full commit SHA or a strict release tag")
        if not attach:
            if release_tag:
                raise ValueError("release_tag needs explicit attach_release=true; use product_ref for preview")
            return {"qualify": "true", "attach": "false", "product_ref": product_ref or workflow_sha,
                    "release_tag": "", "deployment_target": target}
    else:
        raise ValueError("unsupported workflow event")

    # No client creation, lookup, Mac build or attachment for ordinary pushes.
    # Explicit attachment must begin with an already public stable exact tag.
    if not TAG.fullmatch(release_tag):
        raise ValueError("attachment requires a strict release tag")
    client = make_client(repo)
    source = live_source(client, release_tag)
    if not ref_matches(product_ref, release_tag, source):
        raise ValueError("manual product_ref differs from existing release tag")
    _, existing = live_release(client, repo, release_tag, source)
    standard, preview = names_for(release_tag[1:])
    if not set(standard + preview + (SUMS,)) <= set(existing):
        raise ValueError("existing Linux release inventory is incomplete")
    return {"qualify": "true", "attach": "true", "product_ref": source,
            "release_tag": release_tag, "deployment_target": target}


def main():
    event = os.environ["GITHUB_EVENT_NAME"]
    sha = os.environ["GITHUB_SHA"]
    message = subprocess.check_output(["git", "show", "-s", "--format=%B", sha], text=True) if event == "push" else ""
    raw = os.environ.get("REQUESTED_ATTACH", "false")
    if raw not in ("true", "false", ""):
        raise ValueError("invalid attach boolean")
    result = select(event, message, os.environ.get("PRODUCT_REF", ""), os.environ.get("RELEASE_TAG", ""),
                    raw == "true", os.environ.get("REQUESTED_TARGET", ""), sha, os.environ["GITHUB_REPOSITORY"],
                    lambda repo: GitHub(repo, os.environ.get("GH_TOKEN", "")))
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        for key, value in result.items():
            output.write(f"{key}={value}\n")
    print("Selected Mac qualification" if result["qualify"] == "true" else
          "No single valid Mac-Release-Attach trailer: skipped Mac qualification and attachment")


if __name__ == "__main__":
    main()

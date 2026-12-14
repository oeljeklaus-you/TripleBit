#!/usr/bin/env python3
"""Write a cache-only POM, excluding the project's own version from the key."""

import argparse
import ast
import hashlib
import re
from pathlib import Path
from xml.parsers import expat

MAVEN_NAMESPACE = "http://maven.apache.org/POM/4.0.0"
# Match the original cache input generated before SDK releases bumped this value.
CACHE_VERSION = b"0.12.0"
SEEDED_CLI_PLUGIN = "org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath"


def cache_input(pom: bytes) -> bytes:
    parser = expat.ParserCreate(namespace_separator=" ")
    path: list[str] = []
    version_spans: list[tuple[int, int]] = []
    start = None

    def enter(tag, _attrs):
        nonlocal start
        path.append(tag)
        if path == [MAVEN_NAMESPACE + " project", MAVEN_NAMESPACE + " version"]:
            start = parser.CurrentByteIndex

    def leave(_tag):
        if path == [MAVEN_NAMESPACE + " project", MAVEN_NAMESPACE + " version"]:
            assert start is not None
            version_spans.append((start, parser.CurrentByteIndex))
        path.pop()

    parser.StartElementHandler = enter
    parser.EndElementHandler = leave
    parser.Parse(pom, True)
    if len(version_spans) != 1:
        raise ValueError("Expected a single top-level Maven project version")
    left, right = version_spans[0]
    # Fail closed if the version ceases to be a literal; never normalise dependencies.
    version = re.fullmatch(rb"<version>([0-9]+(?:\.[0-9]+){2}(?:[-+][A-Za-z0-9._-]+)?)", pom[left:right])
    if not version:
        raise ValueError("Expected a literal top-level Maven project version")
    return pom[:left + version.start(1)] + CACHE_VERSION + pom[left + version.end(1):]



def include_cli_plugins(data: bytes, integration: str) -> bytes:
    """Include Maven plugin goals pinned outside the POM in the integration test."""
    goals = sorted({
        node.value
        for node in ast.walk(ast.parse(integration))
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value.startswith("org.apache.maven.plugins:")
    })
    if goals == [SEEDED_CLI_PLUGIN]:
        return data
    # This is only a fingerprint input, never a POM given to Maven.
    digest = hashlib.sha256(repr(goals).encode("utf-8")).hexdigest()
    return data + f"\n<!-- integration Maven goals: {digest} -->\n".encode("ascii")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pom", type=Path)
    cli.add_argument("integration", type=Path)
    cli.add_argument("cache_output", type=Path)
    args = cli.parse_args()
    if args.cache_output.resolve() in {args.pom.resolve(), args.integration.resolve()}:
        cli.error("The cache output must not overwrite an input")
    data = include_cli_plugins(cache_input(args.pom.read_bytes()), args.integration.read_text(encoding="utf-8"))
    args.cache_output.parent.mkdir(parents=True, exist_ok=True)
    args.cache_output.write_bytes(data)


if __name__ == "__main__":
    main()

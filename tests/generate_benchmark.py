#!/usr/bin/env python3
"""Emit the deterministic TripleBit benchmark graph to stdout."""
import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("units", type=int, help="Generate four triples per unit")
    parser.add_argument("--skew", action="store_true", help="Share one join hub across 90%% of units")
    args = parser.parse_args()
    if args.units < 501:
        parser.error("at least 501 units are needed for the point workload")
    for i in range(args.units):
        hub = "hot" if args.skew and i % 10 else str(i)
        sys.stdout.write(
            f"<u{i}> <p> <v{i}> .\n"
            f"<u{i}> <q> <w{hub}> .\n"
            f"<v{i}> <r> <w{hub}> .\n"
            f"<w{hub}> <s> <u{i}> .\n"
        )


if __name__ == "__main__":
    main()

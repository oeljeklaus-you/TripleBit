"""Time fresh imports after the exact-scale cross-engine correctness check."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmark_disk import measure
from s3_patents import SCALES


def measure_load(engine, command, database, log):
    elapsed, rss, *_ = measure([str(value) for value in command], log)
    files = [database] if database.is_file() else sorted(p for p in database.rglob("*") if p.is_file())
    if not files:
        raise ValueError(f"{engine} produced no database files")
    return {"engine": engine, "command": list(map(str, command)), "wall_seconds": elapsed,
            "max_rss_mib": rss, "file_count": len(files),
            "logical_bytes": sum(p.stat().st_size for p in files),
            "allocated_bytes": sum(p.stat().st_blocks * 512 for p in files)}


def verified_manifest(scale_dir):
    manifest = json.loads((scale_dir / "manifest.json").read_text())
    correctness = json.loads((scale_dir / "correctness.json").read_text())
    engines = {"triplebit", "jena", "oxigraph"}
    scale = manifest["scale"]
    if scale not in SCALES or correctness["counts"] != dict.fromkeys(engines, scale):
        raise ValueError("all three verified import counts are required")
    for name in ("point", "star", "three-hop"):
        bag = manifest["cases"][name]["bag"]
        if not bag or correctness["queries"][name] != dict.fromkeys(engines, bag):
            raise ValueError(f"missing or differing verified results for {name}")
    return manifest


def imports(scale_dir, cli, jena):
    manifest = verified_manifest(scale_dir)
    scale = manifest["scale"]
    source = scale_dir / "graph.nt"
    observations = []
    for engine in ("triplebit", "jena", "oxigraph"):
        # Read every input byte before every trial to give loaders the same cache treatment.
        with source.open("rb") as nt:
            if hashlib.file_digest(nt, "sha256").hexdigest() != manifest["nt_sha256"]:
                raise ValueError("N-Triples input differs from the verified graph")
        with TemporaryDirectory(dir=scale_dir) as temp:
            db = Path(temp) / "db"
            if engine == "triplebit":
                command = [cli, "build", source, db]
            elif engine == "jena":
                db.mkdir()
                command = [jena / "tdb2.tdbloader", "--loc", db, source]
            else:
                command = [sys.executable, "-c",
                           "import sys; from pyoxigraph import Store, RdfFormat; "
                           "Store(sys.argv[1]).bulk_load(path=sys.argv[2], format=RdfFormat.N_TRIPLES)",
                           db, source]
            observations.append(measure_load(engine, command, db, scale_dir / f"load-{engine}.stdout"))
    return {"scale": scale, "nt_sha256": manifest["nt_sha256"], "input_cache": "read before each load",
            "observations": observations}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale_dir", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("jena_bin", type=Path)
    args = parser.parse_args()
    data = imports(args.scale_dir.resolve(), args.cli.resolve(), args.jena_bin.resolve())
    with (args.scale_dir / "imports.json").open("x") as output:
        json.dump(data, output, indent=2)
        output.write("\n")

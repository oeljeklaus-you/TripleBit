"""A restricted Linux CI worker must still verify the maintenance fixture."""

from contextlib import nullcontext
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
from unittest.mock import patch
import sys

import p0_managed_maintenance_resources as probe


def main():
    raw_scandir, raw_readlink = os.scandir, os.readlink

    def scandir(path):
        path = Path(path)
        if path.parent.parent == Path("/proc") and path.name == "fd":
            # Ensure at least one inaccessible FD is sampled, even for a fast child.
            return nullcontext([SimpleNamespace(path=str(path / "3"))])
        return raw_scandir(path)

    def readlink(path, *args, **kwargs):
        if Path(path).is_relative_to("/proc"):
            raise PermissionError(13, "simulated restricted child metadata")
        return raw_readlink(path, *args, **kwargs)

    with tempfile.TemporaryDirectory(prefix="triplebit-restricted-procfs-") as home:
        with patch.object(os, "scandir", scandir), patch.object(os, "readlink", readlink):
            result = probe.compare(Path(sys.argv[1]).resolve(strict=True), Path(home), 2000, 16, 3, 4)
    for row in result["results"]:
        assert row["procfs_permission_limited"] == ["open_file_descriptors", "vmhwm"]
        assert row["wait4_peak_rss_kib"] > 0 and row["sampled_cli_vmhwm_kib"] is None
        assert row["allocated_bytes_sampled_peak"] >= max(row["allocated_bytes_before"], row["allocated_bytes_after"])
    print("Restricted procfs: partial metrics labeled and both datasets still verified")


if __name__ == "__main__":
    main()

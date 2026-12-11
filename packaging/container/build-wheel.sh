#!/bin/sh
# Build from the checked-out source using only the verified build tools.
set -eu
export PIP_DISABLE_PIP_VERSION_CHECK=1
python -m pip wheel --no-deps --no-build-isolation --no-index \
  --wheel-dir /out/wheels /src/python

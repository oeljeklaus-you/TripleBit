#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
test -n "${FSIZE_SOURCE_PINS_SHA:-}"
python3 -B /bench-code/qualification.py --observe > /bench/fsize-observer-normal-return.json
cmp /bench/fsize-observer-normal-return.json /bench/fsize-observed.json
cat /bench/fsize-observer-normal-return.json

"""Verify an old version token is rejected after a real edit to a fresh synthetic fixture."""
import json
from pathlib import Path
import subprocess
import sys

cli, probe, fixture = (str(Path(p).resolve()) for p in sys.argv[1:4])
if Path(fixture).exists():
    raise ValueError('stale check must use a new disposable fixture')
subprocess.run([probe, 'verify', fixture], check=True)
base = [cli, 'dataset-shortest-path', fixture, '<urn:a>', '<urn:d>',
        '--predicate', '<urn:snap:patent:cites>']
before = json.loads(subprocess.check_output(base + ['--with-version']))
subprocess.run([cli, 'dataset-update', fixture, '-'],
               input=b'INSERT DATA { <urn:a> <urn:snap:patent:cites> <urn:d> . }',
               check=True, capture_output=True)
stale = subprocess.run(base + ['--expect-version', before['version']], capture_output=True)
assert stale.returncode == 4, stale.stderr
after = json.loads(subprocess.check_output(base + ['--with-version']))
assert len(before['edges']) == 2 and len(after['edges']) == 1
assert after['version'] != before['version']
print('PASS: stale exploration version rejected after a real commit')

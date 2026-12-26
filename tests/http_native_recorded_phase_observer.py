"""Private extension: correlate one actual native child per recorded POST."""
from functools import wraps
import json
import os
import subprocess

import http_concurrent_phase_observer as observer
from triplebit_http import server


def install_pid_observer():
    original = subprocess.Popen

    class ObservedPopen(original):
        @wraps(original.__init__)
        def __init__(self, *args, **kwargs):
            trace = observer.current.get()
            active = trace is not None and any(e[0] == "recorded_child_start" for e in trace["events"])
            if active:
                observer.event("spawn_start")
            super().__init__(*args, **kwargs)
            if active:
                observer.event("spawn_end")
                # Fixed identifier from the test harness (or null for the
                # deliberate raw lost-ack control), numeric child PID only.
                data = {"id": trace["id"], "pid": self.pid}
                os.write(2, ("TB_RECORDED_PID " + json.dumps(data, separators=(",", ":")) + "\n").encode("ascii"))
    subprocess.Popen = ObservedPopen


if __name__ == "__main__":
    observer.install()
    install_pid_observer()
    server.main()

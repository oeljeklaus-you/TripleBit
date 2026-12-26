"""One-shot native recorded-write worker with bounded response and a deadline."""
import os
import selectors
import subprocess
import tempfile
import time


class RecordedWorkerDeadline(Exception):
    pass


class RecordedWorkerUnknown(Exception):
    pass


# Native protocol caps error text at 8192 bytes, and successful updates
# return one short, bodyless frame. No reply can legitimately exceed this.
_MAX_REPLY = 8192 + 192


def run_recorded_worker(args, frame, deadline):
    """Run one native protocol frame to EOF, owning the child until reaped.

    A failed or expired exchange never proves the update was not committed.
    Use a bounded file input so one child's pipe cannot block the writer.
    No pooled child, timer callback or asynchronous process-ID ownership.
    """
    child = None

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise RecordedWorkerDeadline()
        return seconds

    try:
        remaining()
        with tempfile.TemporaryFile() as source, selectors.DefaultSelector() as selector:
            source.write(frame)
            source.seek(0)
            remaining()
            child = subprocess.Popen(args, stdin=source, stdout=subprocess.PIPE)
            selector.register(child.stdout, selectors.EVENT_READ)
            result = bytearray()
            while selector.get_map():
                if not selector.select(remaining()):
                    raise RecordedWorkerDeadline()
                chunk = os.read(child.stdout.fileno(), _MAX_REPLY + 1 - len(result))
                if not chunk:
                    selector.unregister(child.stdout)
                    break
                result.extend(chunk)
                if len(result) > _MAX_REPLY:
                    raise RecordedWorkerUnknown()
            if child.wait(timeout=remaining()) != 0:
                raise RecordedWorkerUnknown()
            remaining()
            return bytes(result)
    except subprocess.TimeoutExpired:
        raise RecordedWorkerDeadline() from None
    except (OSError, ValueError, MemoryError):
        raise RecordedWorkerUnknown() from None
    finally:
        if child is not None:
            try:
                try:
                    if child.poll() is None:
                        child.kill()
                finally:
                    # Even an unexpected signal error must not release the
                    # writer gate while the owned native child still exists.
                    child.wait()
            finally:
                child.stdout.close()

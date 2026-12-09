"""Coordinate the management console and replay worker's multi-command native archive reads."""

import fcntl
import os
from contextlib import contextmanager


@contextmanager
def archive_read(archive):
    # The native reader takes its own exclusive file lock separately for each command.
    # Coordinate management readers on the directory so they cannot preempt one another.
    fd = os.open(archive, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)

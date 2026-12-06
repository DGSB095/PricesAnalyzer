import os
from pathlib import Path


class WorkerLock:
    """OS-released lock prevents a second server or CLI worker using the same database."""

    def __init__(self, database_path: Path):
        self.path = Path(str(database_path) + ".worker.lock")
        self.file = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        if self.path.stat().st_size == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            handle.close()
            raise RuntimeError("Another PricesAnalyzer worker is using this database; use its API") from error
        self.file = handle

    def release(self):
        if self.file is not None:
            self.file.close()
            self.file = None

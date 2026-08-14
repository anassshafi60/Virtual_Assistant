import os
import threading
from typing import Any

from jarvis.core.logger import setup_logger
from jarvis.skills import doc_search

_logger = None


def _log():
    global _logger
    if _logger is None:
        _logger = setup_logger()
    return _logger


class IndexWatcher:
    """Keep the file index fresh by reacting to filesystem events.

    Uses a background watchdog observer; safely no-ops if watchdog is not
    installed. Updates are grouped through a small worker thread so rapid
    bursts of events don't hammer SQLite.
    """

    def __init__(self, folders: list[str]) -> None:
        self.folders = [f for f in folders if f]
        self._observer = None
        self._queue_max = 2000
        self._queue: set[tuple[str, str]] = set()
        self._lock = threading.Lock()
        self._worker = None
        self._stop_event = threading.Event()

    def start(self) -> bool:
        """Start watching the configured folders.

        Returns True when watching is active; False when watchdog is
        unavailable, in which case the index stays manual (reindex only).
        """
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except Exception as exc:
            _log().warning("watchdog unavailable; index stays manual: %r", exc)
            return False

        self._worker = threading.Thread(target=self._drain, daemon=True)
        self._worker.start()

        self._observer = Observer()

        class _Handler(FileSystemEventHandler):
            def on_created(self, event):  # noqa: N802
                self._enqueue_path(event)

            def on_deleted(self, event):  # noqa: N802
                self._enqueue_deleted(event.src_path)

            def on_modified(self, event):  # noqa: N802
                self._enqueue_path(event)

            def on_moved(self, event):  # noqa: N802
                self._enqueue_deleted(event.src_path)
                self._enqueue_path(event)

        handler = _Handler()
        # Bind the per-event enqueue helpers to the outer instance so the
        # handler methods can reach _queue/_lock.
        handler._enqueue_path = self._enqueue_path
        handler._enqueue_deleted = self._enqueue_deleted

        for folder in self.folders:
            try:
                self._observer.schedule(handler, folder, recursive=True)
            except Exception as exc:
                _log().warning("Could not watch %r: %r", folder, exc)
        self._observer.start()
        _log().info(
            "Index watcher started on %d folder(s).", len(self.folders)
        )
        return True

    def _enqueue_path(self, event: Any) -> None:
        """Queue an upsert for a created/modified/moved-to path."""
        path = getattr(event, "src_path", None)
        if not path:
            return
        # Only index new/changed paths; deletions handled separately.
        with self._lock:
            if len(self._queue) < self._queue_max:
                self._queue.add(("upsert", path))

    def _enqueue_deleted(self, path: str) -> None:
        """Queue a deletion for a removed/moved-from path."""
        if not path:
            return
        with self._lock:
            if len(self._queue) < self._queue_max:
                self._queue.add(("delete", path))

    def _drain(self) -> None:
        """Worker loop: collect queued events in batches and apply them."""
        while not self._stop_event.is_set():
            self._stop_event.wait(0.5)
            batch = []
            with self._lock:
                if self._queue:
                    batch = list(self._queue)
                    self._queue.clear()
            for op, path in batch:
                try:
                    self._apply(op, path)
                except Exception as exc:
                    _log().debug("Watcher entry %s %r failed: %r", op, path, exc)

    def _apply(self, op: str, path: str) -> None:
        """Apply one queued operation (upsert or delete) to the index."""
        if doc_search._should_skip_path(path):
            return
        if op == "delete":
            doc_search.delete_path(path)
            return
        # upsert
        try:
            is_dir = os.path.isdir(path)
        except OSError:
            is_dir = False
        if not os.path.exists(path) and not is_dir:
            return
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            mtime = 0.0
        filename = os.path.basename(path)
        extension = "(dir)" if is_dir else os.path.splitext(filename)[1].lstrip(".")
        conn = doc_search._connect()
        try:
            doc_search._index_entry(conn, path, filename, extension, mtime)
            conn.commit()
        finally:
            conn.close()

    def stop(self) -> None:
        """Stop watching and wait for the observer and worker to wind down."""
        self._stop_event.set()
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=2)
            except Exception:
                pass
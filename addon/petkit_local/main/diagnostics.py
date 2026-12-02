"""Bounded persistent service diagnostics without recording runtime payloads.

Messages frequently contain device credentials and network data. Persist only
literal log templates from our source plus severity/location and exception
class; the ordinary live log retains its existing behavior. Disk I/O is handled
by a worker so logging cannot stall device traffic.
"""
from __future__ import annotations

import ast
import json
import logging
import logging.handlers
import queue
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache(maxsize=256)
def _templates(path: str) -> dict[int, str]:
    try:
        tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError, SyntaxError):
        return {}
    result = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            value = node.args[0].value
            if isinstance(value, str):
                result[node.lineno] = value[:500]
    return result


class PersistentDiagnostics(logging.Handler):
    """Record only source-code templates, never interpolated runtime values."""

    def __init__(self, data_dir: str, *, capacity: int = 1024) -> None:
        super().__init__(logging.INFO)
        self.path = Path(data_dir) / 'diagnostics' / 'service.jsonl'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._queue: queue.Queue[Any] = queue.Queue(maxsize=capacity)
        self.dropped = 0
        self._sink = logging.handlers.RotatingFileHandler(
            self.path, maxBytes=2 * 1024 * 1024, backupCount=4, encoding='utf-8')
        self._sink.setFormatter(logging.Formatter('%(message)s'))
        self._worker = threading.Thread(target=self._run, name='diagnostic-log', daemon=True)
        self._worker.start()

    def emit(self, record: logging.LogRecord) -> None:
        if not record.name.startswith('petkit_local.'):
            return
        # All runtime values, including exception messages and tracebacks, are
        # omitted. Resolve static source in the worker, never the asyncio loop.
        item = (record.created, record.levelname, record.name, record.pathname,
                record.lineno, record.funcName,
                record.exc_info[0].__name__ if record.exc_info else None)
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            self.dropped += 1

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                timestamp, level, logger, path, line, function, error = item
                template = _templates(path).get(line)
                data = {'ts': timestamp, 'level': level, 'logger': logger,
                        'function': function, 'line': line, 'template': template,
                        'exception_type': error}
                event = logging.LogRecord('diagnostic', logging.INFO, '', 0,
                                          json.dumps(data), (), None)
                self._sink.handle(event)
            except Exception:
                # Never recurse through logging or stop the device service.
                self.dropped += 1
            finally:
                self._queue.task_done()

    def close(self) -> None:
        if getattr(self, '_worker', None) and self._worker.is_alive():
            try:
                self._queue.put_nowait(None)
                self._worker.join(timeout=2)
            except queue.Full:
                pass
        if getattr(self, '_sink', None) and not self._worker.is_alive():
            self._sink.close()
        super().close()

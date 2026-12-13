"""Documents and the GoF Decorator pattern over them."""

from __future__ import annotations

import sqlite3
import time
from abc import ABC, abstractmethod
from pathlib import Path

from smart_docs.ocr import OcrEngine


class Document(ABC):
    @property
    @abstractmethod
    def key(self) -> str:
        """A string that identifies this document's content (used as the cache key)."""

    @abstractmethod
    def parse(self) -> str:
        """Return the text of the document."""


class FileDocument(Document, ABC):
    def __init__(self, path: str | Path):
        self.path = Path(path)

    @property
    def key(self) -> str:
        stat = self.path.stat()
        return f"{self.path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}"


class TextDocument(FileDocument):
    def parse(self) -> str:
        return self.path.read_text(encoding="utf-8").strip()


class ImageDocument(FileDocument):
    """An image whose text is read by OCR (slow: this is what the decorators are for)."""

    def __init__(self, path: str | Path, ocr: OcrEngine):
        super().__init__(path)
        self.ocr = ocr

    def parse(self) -> str:
        return self.ocr.extract_text(self.path)


class DocumentDecorator(Document):
    """Base decorator that forwards the document interface to its wrapped document."""

    def __init__(self, document: Document):
        self.document = document

    @property
    def key(self) -> str:
        return self.document.key

    def parse(self) -> str:
        return self.document.parse()


class TimedDocument(DocumentDecorator):
    """Measures how long parse() takes; keeps it in ``last_duration`` (seconds, None before the first call).

    """

    def __init__(self, document: Document):
        super().__init__(document)
        self.last_duration: float | None = None

    def parse(self) -> str:
        started = time.perf_counter()
        try:
            return self.document.parse()
        finally:
            self.last_duration = time.perf_counter() - started


class SqliteCache:
    """A key -> text cache in SQLite (":memory:" by default, or a file that survives restarts).

    Values are committed on each write so file backed caches survive process restarts.
    """

    def __init__(self, path: str | Path = ":memory:"):
        self._connection = sqlite3.connect(str(path))
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS document_cache (cache_key TEXT PRIMARY KEY, text TEXT NOT NULL)"
        )
        self._connection.commit()

    def get(self, key: str) -> str | None:
        row = self._connection.execute(
            "SELECT text FROM document_cache WHERE cache_key = ?", (key,)
        ).fetchone()
        return None if row is None else str(row[0])

    def put(self, key: str, text: str) -> None:
        self._connection.execute(
            "INSERT INTO document_cache (cache_key, text) VALUES (?, ?) "
            "ON CONFLICT(cache_key) DO UPDATE SET text = excluded.text",
            (key, text),
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()


class CachedDocument(DocumentDecorator):
    """Looks in the cache first (by ``key``); parses and stores only on a miss.

    After parse(), ``hit`` is True if the text came from the cache, False if it was parsed.
    """

    def __init__(self, document: Document, cache: SqliteCache):
        super().__init__(document)
        self.cache = cache
        self.hit = False

    def parse(self) -> str:
        cached = self.cache.get(self.key)
        if cached is not None:
            self.hit = True
            return cached
        self.hit = False
        text = self.document.parse()
        self.cache.put(self.key, text)
        return text

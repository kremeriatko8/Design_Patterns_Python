"""Factory: choose the Document class by file extension. New formats are registered, not hard-coded."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from smart_docs.document import Document, ImageDocument, TextDocument
from smart_docs.ocr import OcrEngine, TesseractAdapter

Creator = Callable[[Path], Document]


class DocumentFactory:
    """.txt/.md -> TextDocument; .png/.jpg/.jpeg/.tif/.tiff -> ImageDocument with the factory's OCR
    (TesseractAdapter if none is given); anything else -> ValueError.

    Creators receive the normalized path and return a document.
    """

    def __init__(self, ocr: OcrEngine | None = None):
        self.ocr = ocr if ocr is not None else TesseractAdapter()
        self._registry: dict[str, Creator] = {}
        for extension in (".txt", ".md"):
            self.register(extension, TextDocument)
        for extension in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            self.register(extension, lambda path, engine=self.ocr: ImageDocument(path, engine))

    def register(self, extension: str, creator: Creator) -> None:
        normalized = extension.strip().lower()
        if not normalized.startswith("."):
            normalized = f".{normalized}"
        if normalized == ".":
            raise ValueError("extension must not be empty")
        self._registry[normalized] = creator

    def create(self, path: str | Path) -> Document:
        file_path = Path(path)
        extension = file_path.suffix.lower()
        try:
            creator = self._registry[extension]
        except KeyError:
            raise ValueError(f"unsupported document type: {extension or '<none>'}") from None
        return creator(file_path)

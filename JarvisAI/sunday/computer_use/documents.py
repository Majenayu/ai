"""Document readers.

txt/md/csv/json are stdlib.  docx/xlsx/pptx are ZIP+XML formats, so they are
read with the stdlib too (text extraction only).  PDF needs an optional
dependency (``pypdf`` or ``PyPDF2``) and raises
:class:`OptionalDependencyError` with an install hint when absent -- it never
fails with a bare ImportError at import time.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Optional, Union
from xml.etree import ElementTree

from .scope import ScopeConfig


class OptionalDependencyError(RuntimeError):
    """A reader needs an optional package that is not installed."""


def _xml_texts(xml_bytes: bytes, tag_suffix: str) -> list[str]:
    root = ElementTree.fromstring(xml_bytes)
    return [el.text for el in root.iter()
            if el.tag.rsplit("}", 1)[-1] == tag_suffix and el.text]


def _read_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml")
    # Paragraphs are w:p; join runs within a paragraph, newline between them.
    root = ElementTree.fromstring(xml)
    paragraphs = []
    for para in root.iter():
        if para.tag.rsplit("}", 1)[-1] == "p":
            text = "".join(el.text or "" for el in para.iter()
                           if el.tag.rsplit("}", 1)[-1] == "t")
            if text.strip():
                paragraphs.append(text)
    return "\n".join(paragraphs)


def _read_xlsx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            for si in root:
                shared.append("".join(el.text or "" for el in si.iter()
                                      if el.tag.rsplit("}", 1)[-1] == "t"))
        lines: list[str] = []
        for name in sorted(n for n in names
                           if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            root = ElementTree.fromstring(archive.read(name))
            for row in root.iter():
                if row.tag.rsplit("}", 1)[-1] != "row":
                    continue
                cells = []
                for cell in row:
                    if cell.tag.rsplit("}", 1)[-1] != "c":
                        continue
                    value_el = next((el for el in cell.iter()
                                     if el.tag.rsplit("}", 1)[-1] in ("v", "t")), None)
                    raw = value_el.text if value_el is not None else ""
                    if cell.get("t") == "s" and raw and raw.isdigit():
                        idx = int(raw)
                        raw = shared[idx] if idx < len(shared) else raw
                    cells.append(raw or "")
                if any(cells):
                    lines.append("\t".join(cells))
        return "\n".join(lines)


def _read_pptx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        slides = sorted(
            (n for n in archive.namelist()
             if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)", n).group(1)),  # type: ignore[union-attr]
        )
        chunks = []
        for name in slides:
            texts = _xml_texts(archive.read(name), "t")
            if texts:
                chunks.append("\n".join(texts))
        return "\n\n".join(chunks)


def _read_pdf(path: Path) -> str:
    reader_cls = None
    for module_name in ("pypdf", "PyPDF2"):
        try:
            module = __import__(module_name)
            reader_cls = module.PdfReader
            break
        except ImportError:
            continue
    if reader_cls is None:
        raise OptionalDependencyError(
            "PDF reading needs an optional dependency: pip install pypdf")
    reader = reader_cls(str(path))
    return "\n\n".join((page.extract_text() or "") for page in reader.pages)


def read_document(
    path: Union[str, Path], scope: Optional[ScopeConfig] = None
) -> str:
    """Extract text from a document, enforcing scope when one is given."""
    target = scope.check(path) if scope is not None else Path(path)
    if not target.is_file():
        raise FileNotFoundError(target)
    suffix = target.suffix.lower()
    if suffix in (".txt", ".md", ".markdown", ".log"):
        return target.read_text(encoding="utf-8", errors="replace")
    if suffix == ".csv":
        rows = list(csv.reader(io.StringIO(
            target.read_text(encoding="utf-8", errors="replace"))))
        return "\n".join("\t".join(row) for row in rows)
    if suffix == ".json":
        data = json.loads(target.read_text(encoding="utf-8"))
        return json.dumps(data, indent=2, ensure_ascii=False)
    if suffix == ".docx":
        return _read_docx(target)
    if suffix == ".xlsx":
        return _read_xlsx(target)
    if suffix == ".pptx":
        return _read_pptx(target)
    if suffix == ".pdf":
        return _read_pdf(target)
    raise ValueError(f"unsupported document type: {suffix or '(none)'}")

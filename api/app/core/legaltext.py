"""Extracción de texto de documentos legales (PDF/DOCX/TXT/MD).

El texto extraído es lo que la web renderiza en /terminos — el archivo
original también se conserva en storage para descarga fiel.
"""

import io
import re
import xml.etree.ElementTree as ET
import zipfile

SUPPORTED_EXTENSIONS = {"pdf", "docx", "txt", "md"}

_CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}

_MAX_TEXT_CHARS = 300_000


def extension_of(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def content_type_for(ext: str) -> str:
    return _CONTENT_TYPES.get(ext, "application/octet-stream")


def extract_text(filename: str, data: bytes) -> str:
    """Texto plano del documento; ValueError si no se puede extraer."""
    ext = extension_of(filename)
    if ext in ("txt", "md"):
        text = data.decode("utf-8", errors="replace")
    elif ext == "docx":
        text = _docx_text(data)
    elif ext == "pdf":
        text = _pdf_text(data)
    else:
        raise ValueError(f"formato no soportado: {ext or filename!r}")
    return _normalize(text)


def _normalize(text: str) -> str:
    # Surrogates sueltos (docx mal codificado) rompen UTF-8/JSON — fuera.
    text = re.sub(r"[\ud800-\udfff]", "", text)
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return out[:_MAX_TEXT_CHARS]


def _docx_text(data: bytes) -> str:
    """DOCX = zip con word/document.xml; se concatenan los <w:p>."""
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            xml = zf.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as e:
        raise ValueError("docx inválido o corrupto") from e
    root = ET.fromstring(xml)
    paragraphs = [
        "".join(t.text or "" for t in p.iter(f"{ns}t"))
        for p in root.iter(f"{ns}p")
    ]
    return "\n".join(paragraphs)


def _pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:  # pragma: no cover
        raise ValueError("extracción PDF no disponible en este entorno") from e
    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as e:
        raise ValueError("pdf inválido o corrupto") from e

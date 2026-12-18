"""Spec D-A3: adjuntos documento del chat (PDF/docx/xlsx/txt/csv) se
extraen vía media-gateway extract_document — antes el chat los aceptaba
pero el asistente no podía leerlos."""



from app.domains.vigilancia.chat_api import _process_attachment


class _FakeMedia:
    configured = True

    def __init__(self):
        self.calls = []

    async def analyze_image(self, b64, prompt):
        self.calls.append(("image",))
        return "un documento de identidad"

    async def transcribe_audio(self, b64, name):
        self.calls.append(("audio",))
        return "hola"

    async def extract_document(self, b64, filename):
        self.calls.append(("doc", filename))
        return "PARTE POLICIAL N 1234 — comercio reporta robo de mercadería"


class _FakeStorage:
    def __init__(self, payload: bytes):
        self.payload = payload

    async def get(self, key):
        return self.payload


class _Att:
    def __init__(self, ct, name="doc.pdf"):
        self.key = "chat/seg/abc123.pdf"
        self.name = name
        self.content_type = ct


PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def test_pdf_se_extrae_como_documento():
    media = _FakeMedia()
    storage = _FakeStorage(b"%PDF-1.4 fake")
    text, meta = await _process_attachment(_Att(PDF_MIME), storage, media)
    assert media.calls == [("doc", "doc.pdf")]
    assert "contenido del documento" in text
    assert "PARTE POLICIAL" in text
    assert "document_text" in meta


async def test_docx_y_xlsx_tambien():
    for mime, name in [(DOCX_MIME, "parte.docx"), (XLSX_MIME, "inventario.xlsx")]:
        media = _FakeMedia()
        text, meta = await _process_attachment(
            _Att(mime, name), _FakeStorage(b"PK fake"), media
        )
        assert media.calls[0][0] == "doc", mime
        assert text and "contenido del documento" in text


async def test_texto_plano_y_csv():
    for mime in ("text/plain", "text/csv"):
        media = _FakeMedia()
        text, _ = await _process_attachment(_Att(mime), _FakeStorage(b"hola"), media)
        assert media.calls[0][0] == "doc"
        assert text


async def test_imagen_sigue_por_vision_no_documento():
    media = _FakeMedia()
    att = _Att("image/jpeg", "foto.jpg")
    text, _ = await _process_attachment(att, _FakeStorage(b"img"), media)
    assert media.calls == [("image",)]


async def test_audio_sigue_por_stt():
    media = _FakeMedia()
    att = _Att("audio/ogg", "nota.ogg")
    text, _ = await _process_attachment(att, _FakeStorage(b"aud"), media)
    assert media.calls == [("audio",)]


async def test_documento_vacio_no_inventa_contenido():
    class _EmptyMedia(_FakeMedia):
        async def extract_document(self, b64, filename):
            return ""

    media = _EmptyMedia()
    text, meta = await _process_attachment(_Att(PDF_MIME), _FakeStorage(b"%PDF"), media)
    assert text is None and meta is None


async def test_extract_document_client_error_fail_soft():
    media = _FakeMedia()

    async def boom(b64, filename):
        raise RuntimeError("gateway down")

    media.extract_document = boom
    text, meta = await _process_attachment(_Att(PDF_MIME), _FakeStorage(b"%PDF"), media)
    assert text is None and meta is None


async def test_trunca_documentos_largos():
    class _LongMedia(_FakeMedia):
        async def extract_document(self, b64, filename):
            return "x" * 10000

    media = _LongMedia()
    text, meta = await _process_attachment(_Att(PDF_MIME), _FakeStorage(b"%PDF"), media)
    # el campo text para el runtime queda acotado (3000 + prefijo)
    assert len(text) < 3100
    assert len(meta["document_text"]) == 4000

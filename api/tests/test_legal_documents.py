"""Publicación de documentos legales (términos/privacidad) — T legal-docs.

- POST /vigilancia/staff/legal/ solo plataforma, versiona y audita.
- GET /vigilancia/legal/{kind}/ + /file/ públicos con rate-limit.
"""

import io
import zipfile

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}


def _upload(client, filename, data, kind="terms", title=None, headers=ADMIN):
    form = {"kind": kind}
    if title:
        form["title"] = title
    return client.post(
        "/vigilancia/staff/legal/",
        data=form,
        files={"file": (filename, data)},
        headers=headers,
    )


def _make_docx(paragraphs):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(
        f"<w:p><w:r><w:t xml:space='preserve'>{p}</w:t></w:r></w:p>"
        for p in paragraphs
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f"<w:document {ns}><w:body>{body}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


def _make_pdf(text):
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, text)
    c.save()
    return buf.getvalue()


async def test_publish_txt_and_public_get(client, db):
    r = await _upload(client, "terminos.txt", b"Clausula uno.\n\nClausula dos.")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "terms"
    assert body["version"] == 1
    assert body["is_active"] is True

    pub = await client.get("/vigilancia/legal/terms/")
    assert pub.status_code == 200
    data = pub.json()
    assert "Clausula uno." in data["content_text"]
    assert "Clausula dos." in data["content_text"]
    assert data["title"] == "Términos y Condiciones"
    assert data["version"] == 1
    assert data["download_url"] == "/vigilancia/legal/terms/file/"


async def test_publish_replaces_previous_version(client, db):
    await _upload(client, "v1.txt", b"version uno")
    r = await _upload(client, "v2.txt", b"version dos corregida")
    assert r.status_code == 201
    assert r.json()["version"] == 2

    pub = await client.get("/vigilancia/legal/terms/")
    assert "version dos" in pub.json()["content_text"]
    assert "version uno" not in pub.json()["content_text"]

    hist = await client.get("/vigilancia/staff/legal/", headers=ADMIN)
    assert hist.status_code == 200
    rows = hist.json()
    assert len(rows) == 2
    assert sum(1 for x in rows if x["is_active"]) == 1


async def test_publish_requires_auth(client, db):
    r = await _upload(client, "t.txt", b"hola", headers={})
    assert r.status_code in (401, 403)


async def test_publish_rejects_bad_kind_and_ext(client, db):
    r = await _upload(client, "t.txt", b"hola", kind="contract")
    assert r.status_code == 422
    r = await _upload(client, "malware.exe", b"MZ\x90", headers=ADMIN)
    assert r.status_code == 415


async def test_publish_docx_extracts_text(client, db):
    docx = _make_docx(["Primera clausula", "Segunda clausula"])
    r = await _upload(client, "terminos.docx", docx)
    assert r.status_code == 201, r.text
    pub = await client.get("/vigilancia/legal/terms/")
    text = pub.json()["content_text"]
    assert "Primera clausula" in text
    assert "Segunda clausula" in text


async def test_publish_pdf_extracts_text_and_file_downloads(client, db):
    pdf = _make_pdf("Terminos legales AmasuIA")
    r = await _upload(client, "terminos.pdf", pdf)
    assert r.status_code == 201, r.text

    pub = await client.get("/vigilancia/legal/terms/")
    assert pub.status_code == 200
    assert "Terminos legales" in pub.json()["content_text"]
    assert pub.json()["content_type"] == "application/pdf"

    f = await client.get("/vigilancia/legal/terms/file/")
    assert f.status_code == 200
    assert f.content == pdf
    assert f.headers["content-type"].startswith("application/pdf")
    assert "inline" in f.headers["content-disposition"]


async def test_public_get_404_without_document(client, db):
    r = await client.get("/vigilancia/legal/privacy/")
    assert r.status_code == 404
    r = await client.get("/vigilancia/legal/nope/")
    assert r.status_code == 404


async def test_publish_audited(client, db):
    await _upload(client, "t.txt", b"auditame")
    from sqlalchemy import select

    from app.domains.vigilancia.models import AuditLog

    rows = (
        (await db.execute(select(AuditLog).where(AuditLog.action == "legal_publish")))
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].actor_user_id == "admin-key"
    assert rows[0].resource == "legal_documents"

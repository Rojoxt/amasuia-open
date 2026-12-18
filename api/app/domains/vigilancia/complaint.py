"""PDF de denuncia con respaldo de evidencia (T36).

Genera una constancia imprimible para comisaría/fiscalía:

- folio: sha256 sobre los datos canónicos del caso (incidente +
  chain_hash de cada evento) — cualquiera puede recomputarlo y
  comprobar que el documento no fue alterado.
- watermark: texto diagonal configurable (evidence_pdf_watermark).
- Cada evento lista su estado de verificación Ed25519 + hash-chain
  (evidence.verify_event) — el PDF declara la cadena de custodia.
"""

import hashlib
from datetime import UTC, datetime
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as _canvas
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def complaint_folio(incident, events: list) -> str:
    """Folio verificable: sha256 del contenido canónico del caso.

    Se computa ANTES de renderizar — va impreso en el PDF y se guarda
    en la entrega; si alguien modifica el documento, el folio ya no
    corresponde a los datos del incidente."""
    opened = incident.opened_at
    opened_iso = (
        opened.astimezone(UTC).isoformat()
        if opened and opened.tzinfo
        else opened.isoformat()
        if opened
        else ""
    )
    chain = "|".join(e.chain_hash or "-" for e in events)
    canon = (
        f"AMASUIA-DENUNCIA|{incident.id}|{incident.site_id}|{incident.kind}"
        f"|{opened_iso}|{chain}"
    )
    return hashlib.sha256(canon.encode()).hexdigest()


def _watermark(text: str):
    def draw(c: _canvas.Canvas, _doc) -> None:
        c.saveState()
        c.setFont("Helvetica-Bold", 60)
        c.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.08))
        c.translate(105 * mm, 148 * mm)
        c.rotate(35)
        c.drawCentredString(0, 0, text)
        c.restoreState()

    return draw


def build_complaint_pdf(
    incident,
    site_name: str,
    rows: list[dict],
    watermark: str,
    generated_by: str,
) -> tuple[bytes, str]:
    """Renderiza el PDF. rows: [{event, camera_name, verify}]."""
    events = [r["event"] for r in rows]
    folio = complaint_folio(incident, events)

    styles = getSampleStyleSheet()
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        title=f"Denuncia AmasuIA #{incident.id}",
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
    )

    story = [
        Paragraph(
            "<b>AMASUIA — Constancia de denuncia digital</b>",
            styles["Title"],
        ),
        Spacer(1, 4 * mm),
        Paragraph(
            f"Folio: <font face='Courier'>{folio[:16]}…{folio[-8:]}</font>",
            styles["Normal"],
        ),
        Paragraph(
            "Verificación pública del folio: recomputar sha256 sobre los "
            "datos del incidente y la cadena de eventos, o consultar "
            "/vigilancia/evidence/verify/{evento} por cada evento.",
            styles["Normal"],
        ),
        Spacer(1, 6 * mm),
        Paragraph("<b>1. Datos del incidente</b>", styles["Heading2"]),
        Table(
            [
                ["Incidente", f"#{incident.id}"],
                ["Predio", site_name],
                ["Tipo", incident.kind],
                ["Severidad", incident.severity],
                ["Estado", incident.status],
                [
                    "Apertura",
                    incident.opened_at.isoformat() if incident.opened_at else "-",
                ],
                ["Generado por", generated_by],
                ["Generado el", datetime.now(UTC).isoformat()],
            ],
            colWidths=[40 * mm, 120 * mm],
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                ]
            ),
        ),
        Spacer(1, 6 * mm),
        Paragraph("<b>2. Cronología de eventos</b>", styles["Heading2"]),
    ]

    timeline = [["#", "Fecha/hora", "Cámara", "Origen", "Detecciones"]]
    for r in rows:
        ev = r["event"]
        objs = ", ".join(
            f"{o.get('class', '?')} {o.get('score', 0) * 100:.0f}%"
            for o in (ev.objects or [])
        ) or "-"
        timeline.append(
            [
                str(ev.id),
                ev.ts.strftime("%Y-%m-%d %H:%M:%S") if ev.ts else "-",
                r["camera_name"],
                ev.source,
                objs,
            ]
        )
    story.append(
        Table(
            timeline,
            colWidths=[12 * mm, 38 * mm, 45 * mm, 25 * mm, 55 * mm],
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            ),
        )
    )

    story += [
        Spacer(1, 6 * mm),
        Paragraph("<b>3. Cadena de custodia criptográfica</b>", styles["Heading2"]),
    ]
    custody = [
        [
            "Evento",
            "Firma Ed25519",
            "Contenido",
            "Eslabón",
            "Cadena",
            "Íntegro",
        ]
    ]
    for r in rows:
        v = r["verify"]

        def flag(x) -> str:
            return "✓" if x else ("—" if x is None else "✗")

        custody.append(
            [
                str(v["event_id"]),
                flag(v["signature_valid"]),
                flag(v["content_integrity"]),
                flag(v["chain_ok"]),
                flag(v["chain_forward_ok"]),
                flag(v["tamper_evident"]),
            ]
        )
    story.append(
        Table(
            custody,
            colWidths=[18 * mm] + [28 * mm] * 5,
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            ),
        )
    )
    story += [
        Spacer(1, 6 * mm),
        Paragraph(
            "<i>Este documento es una constancia generada por la plataforma "
            "AmasuIA. La evidencia original (snapshots, clips y firmas) "
            "permanece en custodia digital; su integridad puede verificarse "
            "de forma independiente con las claves públicas del edge.</i>",
            styles["Normal"],
        ),
    ]

    doc.build(story, onFirstPage=_watermark(watermark),
              onLaterPages=_watermark(watermark))
    return buf.getvalue(), folio

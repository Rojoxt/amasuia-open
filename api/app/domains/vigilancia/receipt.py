"""Comprobantes privados. Solo se imprimen campos estructurados."""

from datetime import UTC, datetime
from io import BytesIO
from zoneinfo import ZoneInfo

from fastapi import Response
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

LIMA = ZoneInfo("America/Lima")
SEARCH = {
    "pending": "Pendiente de autorización o revisión",
    "no_cameras": "Sin cámaras asignadas",
    "partial": "Revisión parcial",
    "fulfilled": "Resultados disponibles",
    "denied": "Sin autorización",
    "no_match": "Sin coincidencias registradas",
    "expired": "Plazo vencido",
}
STATES = {
    "open": "Abierta",
    "confirmed": "Confirmada",
    "tracking": "En seguimiento",
    "resolved": "Resuelta",
    "false_positive": "Falso positivo",
    "expired": "Expirada",
}
CATEGORIES = {"person": "Persona", "car": "Vehículo", "dog": "Perro", "cat": "Gato"}


def local_time(value: datetime) -> str:
    return value.astimezone(LIMA).strftime("%d/%m/%Y   %H:%M")


def receipt(reference: str, rows: list[tuple[str, str]]) -> Response:
    buf = BytesIO()
    pdf = Canvas(buf, pagesize=A4)
    pdf.setTitle("Comprobante de registro")
    pdf.setAuthor("AmasuIA")

    def line(y, text, size=11, color="#162543", bold=False, x=48):
        pdf.setFillColor(color)
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(x, y, text)

    line(773, "AmasuIA", 18, "#B43224", True)
    line(773, "DOCUMENTO PRIVADO", 9, "#475569", True, 446)
    line(713, "Comprobante de registro", 26, bold=True)
    line(680, reference, 16, "#B43224", True)
    pdf.setStrokeColor("#DFE5EB")
    for index, (label, value) in enumerate(rows):
        y = 616 - index * 48
        pdf.line(48, y + 22, 547, y + 22)
        line(y, label, 10, "#475569")
        line(y, value, 11, bold=True, x=208)
    pdf.setFillColor("#F1F5F9")
    pdf.roundRect(48, 130, 499, 95, 8, fill=1, stroke=0)
    line(197, "Alcance del comprobante", 11, bold=True, x=62)
    line(
        175,
        "Acredita el registro en AmasuIA. No es una denuncia policial ni confirma",
        10,
        x=62,
    )
    line(
        160,
        "los hechos, el envío de alertas o la custodia de fotos y videos.",
        10,
        x=62,
    )
    line(
        80,
        f"Emitido el {local_time(datetime.now(UTC))}   /   Horas de Lima, Perú",
        10,
        "#475569",
    )
    pdf.showPage()
    pdf.save()
    return Response(
        buf.getvalue(),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="amasuia-{reference}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )

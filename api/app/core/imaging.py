"""pHash perceptual de snapshots (T65).

DCT-II separable sobre una imagen 32x32 en grises: los 64 bits de
baja frecuencia (8x8) comparados contra la mediana producen un hash
robusto a compresión/iluminación — la misma escena da el mismo hash
aunque el JPEG cambie bytes. Dos eventos con distancia de Hamming
baja son la misma escena (bandera moviéndose, luz, compresión).
"""

import io

import numpy as np

_N = 32
_K = (2 * np.arange(_N) + 1)[:, None] * np.arange(_N)[None, :] / (2 * _N)
_COS = np.cos(np.pi * _K)
_DCT = _COS * np.sqrt(np.where(np.arange(_N) == 0, 1 / _N, 2 / _N))[None, :]


def phash(data: bytes) -> str | None:
    """64-bit perceptual hash en hex (16 chars). None si no decodifica."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("L").resize(
            (_N, _N), Image.LANCZOS
        )
        dct = _DCT @ np.asarray(img, dtype=np.float64) @ _DCT.T
        low = dct[:8, :8]
        bits = (low > np.median(low)).flatten()
        v = 0
        for b in bits:
            v = (v << 1) | int(b)
        return f"{v:016x}"
    except Exception:
        return None


def hamming(a: str | None, b: str | None) -> int | None:
    """Distancia de Hamming entre dos phash hex; None si falta alguno."""
    if not a or not b:
        return None
    try:
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    except ValueError:
        return None


def thumbnail(data: bytes, max_w: int = 480, quality: int = 62) -> bytes | None:
    """JPEG reducido para listados (T-web): el original firmado nunca
    se toca — la miniatura es un derivado cacheable aparte."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("RGB")
        if img.width > max_w:
            img = img.resize(
                (max_w, int(img.height * max_w / img.width)), Image.LANCZOS
            )
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=True)
        return buf.getvalue()
    except Exception:
        return None


_PALETTE = (
    # nombre, (r,g,b) de referencia — matching por distancia euclídea
    # al promedio del recorte (rostro/ropa del bbox, no el fondo).
    ("negro", (30, 30, 30)),
    ("gris", (130, 130, 130)),
    ("blanco", (235, 235, 235)),
    ("rojo", (200, 40, 40)),
    ("naranja", (230, 130, 30)),
    ("amarillo", (230, 210, 60)),
    ("verde", (60, 160, 70)),
    ("azul", (50, 90, 190)),
    ("morado", (130, 60, 160)),
    ("marrón", (120, 80, 50)),
    ("rosado", (230, 150, 180)),
)


def dominant_color(data: bytes, box: list[float] | None = None) -> str | None:
    """Color dominante del recorte `box` (bbox normalizado 0..1) — None
    usa la imagen completa. Devuelve un nombre de paleta gruesa: es una
    señal débil de apariencia (T79) para el matcher de tracking, no
    re-identificación biométrica."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("RGB")
        w, h = img.size
        if box:
            x1, y1, x2, y2 = box[:4]
            crop_box = (
                max(0, int(x1 * w)),
                max(0, int(y1 * h)),
                min(w, int(x2 * w)),
                min(h, int(y2 * h)),
            )
            if crop_box[2] <= crop_box[0] or crop_box[3] <= crop_box[1]:
                return None
            img = img.crop(crop_box)
        px = np.asarray(img.resize((8, 8)), dtype=np.float64).mean(axis=(0, 1))
        return min(_PALETTE, key=lambda p: float(np.sum((px - np.array(p[1])) ** 2)))[0]
    except Exception:
        return None


def blur_boxes(
    data: bytes, boxes: list[list[float]], radius: int = 14
) -> bytes | None:
    """Redacción de privacidad (T67): Gaussian blur sobre regiones
    [x1,y1,x2,y2] normalizadas 0..1. Devuelve JPEG nuevo — el original
    firmado nunca se toca."""
    try:
        from PIL import Image, ImageFilter

        img = Image.open(io.BytesIO(data)).convert("RGB")
        w, h = img.size
        for x1, y1, x2, y2 in boxes:
            box = (
                max(0, int(x1 * w)),
                max(0, int(y1 * h)),
                min(w, int(x2 * w)),
                min(h, int(y2 * h)),
            )
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            img.paste(img.crop(box).filter(ImageFilter.GaussianBlur(radius)), box)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        return buf.getvalue()
    except Exception:
        return None

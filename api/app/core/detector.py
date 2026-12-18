"""Inferencia ONNX para el worker (T61): segunda pasada sobre el
snapshot del evento con un modelo más pesado que el del edge.

Sin cv2 (la imagen del API no carga opencv): decode/resize con PIL y
preprocess + NMS en numpy puro. El modelo se baja del registro
firmado (models_registry) — onnxruntime se importa lazy para que el
proceso API pueda arrancar sin él si solo sirve requests.
"""

import io
import logging

import numpy as np

log = logging.getLogger(__name__)

_INPUT = 640  # lado del tensor de entrada YOLOv8

# COCO-80 — el orden es parte del contrato del modelo ONNX.
COCO_CLASSES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus",
    "train", "truck", "boat", "traffic light", "fire hydrant",
    "stop sign", "parking meter", "bench", "bird", "cat", "dog",
    "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe",
    "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat",
    "baseball glove", "skateboard", "surfboard", "tennis racket",
    "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl",
    "banana", "apple", "sandwich", "orange", "broccoli", "carrot",
    "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop",
    "mouse", "remote", "keyboard", "cell phone", "microwave", "oven",
    "toaster", "sink", "refrigerator", "book", "clock", "vase",
    "scissors", "teddy bear", "hair drier", "toothbrush",
]


def _preprocess(jpeg: bytes) -> np.ndarray:
    """JPEG → tensor (1,3,S,S) float32. Resize directo como el edge
    (el aspect-ratio se distorsiona igual que en SnapshotVerifier —
    bboxes se devuelven normalizados y compensan)."""
    from PIL import Image

    img = Image.open(io.BytesIO(jpeg)).convert("RGB").resize(
        (_INPUT, _INPUT), Image.BILINEAR
    )
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return arr.transpose(2, 0, 1)[np.newaxis]


def nms(
    boxes: np.ndarray, scores: np.ndarray, iou_thr: float = 0.45
) -> np.ndarray:
    """NMS greedier numpy: boxes (N,4) xyxy, scores (N,) → idx keep."""
    order = scores.argsort()[::-1]
    keep: list[int] = []
    x1, y1, x2, y2 = boxes.T
    areas = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)
    while order.size:
        i = order[0]
        keep.append(int(i))
        rest = order[1:]
        inter = (
            np.maximum(0, np.minimum(x2[i], x2[rest]) - np.maximum(x1[i], x1[rest]))
            * np.maximum(0, np.minimum(y2[i], y2[rest]) - np.maximum(y1[i], y1[rest]))
        )
        iou = inter / np.maximum(areas[i] + areas[rest] - inter, 1e-9)
        order = rest[iou <= iou_thr]
    return np.asarray(keep, dtype=int)


def postprocess(
    output: np.ndarray, conf_thr: float, iou_thr: float = 0.45
) -> list[dict]:
    """Salida YOLOv8 (1,84,8400) o (1,8400,84) → [{cls,score,bbox}]
    con bbox [x1,y1,x2,y2] normalizado 0..1 del frame original."""
    preds = output[0]
    if preds.shape[0] < preds.shape[1]:  # (84,8400) → (8400,84)
        preds = preds.T
    scores = preds[:, 4:]
    cls_ids = scores.argmax(axis=1)
    confs = scores.max(axis=1)
    mask = confs >= conf_thr
    boxes_cxcywh = preds[mask, :4]
    confs, cls_ids = confs[mask], cls_ids[mask]
    if not len(boxes_cxcywh):
        return []
    b = np.empty_like(boxes_cxcywh)
    b[:, 0] = boxes_cxcywh[:, 0] - boxes_cxcywh[:, 2] / 2
    b[:, 1] = boxes_cxcywh[:, 1] - boxes_cxcywh[:, 3] / 2
    b[:, 2] = boxes_cxcywh[:, 0] + boxes_cxcywh[:, 2] / 2
    b[:, 3] = boxes_cxcywh[:, 1] + boxes_cxcywh[:, 3] / 2
    b = np.clip(b / _INPUT, 0.0, 1.0)
    out = [
        {
            "cls": COCO_CLASSES[c] if c < len(COCO_CLASSES) else f"class_{c}",
            "score": float(round(confs[i], 3)),
            "bbox": [round(float(v), 4) for v in b[i]],
        }
        for i in nms(b, confs, iou_thr)
        for c in [int(cls_ids[i])]
    ]
    return sorted(out, key=lambda d: d["score"], reverse=True)


class OnnxDetector:
    """Sesión ONNX perezosa sobre el artefacto del registro."""

    def __init__(self, model_path: str, conf: float) -> None:
        import onnxruntime as ort

        self.conf = conf
        self.session = ort.InferenceSession(
            model_path, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name

    def infer(self, jpeg: bytes) -> list[dict]:
        blob = _preprocess(jpeg)
        (out,) = self.session.run(None, {self.input_name: blob})
        return postprocess(out, self.conf)


_detectors: dict[str, OnnxDetector] = {}


def get_detector(model_path: str, conf: float) -> OnnxDetector:
    """Singleton por path — cargar el ONNX cuesta ~1s, se reusa."""
    if model_path not in _detectors:
        _detectors[model_path] = OnnxDetector(model_path, conf)
    return _detectors[model_path]

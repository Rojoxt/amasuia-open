"""Evaluación del detector sobre dataset etiquetado (T66).

Dataset en formato YOLO:
    dataset/
      images/*.jpg
      labels/*.txt     # <cls_id> <cx> <cy> <w> <h>  (normalizados)
      classes.txt      # un nombre por línea (índice = cls_id)

Uso (dentro del contenedor del worker):
    python scripts/eval_detector.py --model /data/models/yolov8m.onnx \
        --dataset /data/eval-set --conf 0.25 --iou 0.5

Reporta por clase y global: precision, recall, falsos positivos,
latencia media. `compute_metrics` es puro y testeable sin modelo.
"""

import argparse
import json
import sys
import time
from pathlib import Path


def _iou(a: list[float], b: list[float]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(area_a + area_b - inter, 1e-9)


def compute_metrics(
    preds: dict[str, list[dict]],
    truths: dict[str, list[dict]],
    iou_thr: float = 0.5,
) -> dict:
    """Precision/recall por clase con matching greedy por score.

    preds/truths: {image_id: [{cls, score?, bbox:[x1,y1,x2,y2]}]}.
    bbox en cualquier escala mientras sea consistente entre ambos."""
    per_class: dict[str, dict] = {}
    classes = {t["cls"] for ts in truths.values() for t in ts} | {
        p["cls"] for ps in preds.values() for p in ps
    }
    for cls in classes:
        tp = fp = fn = 0
        for img in set(preds) | set(truths):
            ps = sorted(
                [p for p in preds.get(img, []) if p["cls"] == cls],
                key=lambda p: -p.get("score", 1.0),
            )
            ts = [t for t in truths.get(img, []) if t["cls"] == cls]
            matched: set[int] = set()
            for p in ps:
                hit = next(
                    (
                        j
                        for j, t in enumerate(ts)
                        if j not in matched
                        and _iou(p["bbox"], t["bbox"]) >= iou_thr
                    ),
                    None,
                )
                if hit is None:
                    fp += 1
                else:
                    tp += 1
                    matched.add(hit)
            fn += len(ts) - len(matched)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        per_class[cls] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
        }
    tp_t = sum(v["tp"] for v in per_class.values())
    fp_t = sum(v["fp"] for v in per_class.values())
    fn_t = sum(v["fn"] for v in per_class.values())
    return {
        "per_class": per_class,
        "totals": {
            "tp": tp_t,
            "fp": fp_t,
            "fn": fn_t,
            "precision": round(tp_t / (tp_t + fp_t), 4) if tp_t + fp_t else 0.0,
            "recall": round(tp_t / (tp_t + fn_t), 4) if tp_t + fn_t else 0.0,
        },
    }


def _load_truths(dataset: Path, classes: list[str]) -> dict[str, list[dict]]:
    truths = {}
    for label_file in sorted((dataset / "labels").glob("*.txt")):
        items = []
        for line in label_file.read_text().splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            cid, cx, cy, w, h = int(parts[0]), *map(float, parts[1:5])
            items.append(
                {
                    "cls": classes[cid] if cid < len(classes) else str(cid),
                    "bbox": [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
                }
            )
        truths[label_file.stem] = items
    return truths


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.5)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.core.detector import OnnxDetector

    dataset = Path(args.dataset)
    classes = (dataset / "classes.txt").read_text().split()
    truths = _load_truths(dataset, classes)
    det = OnnxDetector(args.model, args.conf)

    preds, lat_ms = {}, []
    for img_path in sorted((dataset / "images").glob("*")):
        t0 = time.perf_counter()
        preds[img_path.stem] = det.infer(img_path.read_bytes())
        lat_ms.append((time.perf_counter() - t0) * 1000)

    report = compute_metrics(preds, truths, args.iou)
    report["latency_ms"] = {
        "mean": round(sum(lat_ms) / len(lat_ms), 1) if lat_ms else 0,
        "images": len(lat_ms),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

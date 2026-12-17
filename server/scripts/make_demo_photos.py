"""Generate the synthetic demo photos and their fixtures (AD-4). Fixtures are marked
source=synthetic-demo; real photos get recorded fixtures from live API calls."""
import json
from pathlib import Path

import cv2
import numpy as np

from yantrasetu.vision import llm

OUT = Path(__file__).resolve().parents[2] / "demo"
OUT.mkdir(exist_ok=True)
rng = np.random.default_rng(7)


def markings():
    img = np.full((900, 900, 3), (168, 176, 180), np.uint8)
    img += rng.integers(0, 18, img.shape, dtype=np.uint8)
    c = (450, 450)
    cv2.circle(img, c, 380, (120, 126, 130), -1)
    cv2.circle(img, c, 360, (200, 204, 206), -1)
    cv2.circle(img, c, 200, (40, 40, 44), -1)  # rubber seal face
    cv2.circle(img, c, 150, (190, 194, 196), -1)
    cv2.circle(img, c, 120, (60, 60, 60), -1)  # bore
    for text, ang in (("SKF", -70), ("6205-2RS1/C3", 0), ("MADE IN INDIA", 70)):
        M = cv2.getRotationMatrix2D(c, ang, 1.0)
        layer = np.zeros_like(img)
        cv2.putText(layer, text, (c[0] - 22 * len(text) // 1, c[1] - 255), cv2.FONT_HERSHEY_DUPLEX, 1.5,
                    (235, 235, 235), 3, cv2.LINE_AA)
        layer = cv2.warpAffine(layer, M, (900, 900))
        img = np.where(layer > 0, layer, img)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    p = OUT / "demo-markings.jpg"
    cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return p, {"legible": True, "text": "SKF 6205-2RS1/C3 MADE IN INDIA", "part_numbers": ["6205-2RS1/C3"],
               "brand": "SKF"}


ROWS = [
    ("Bearing 6206 ZZ", "4 nos", 4, "nos"),
    ("Oil seal 40x62x8 TC", "10", 10, None),
    ("V belt B-48", "3", 3, None),
    ("6305 2RS C3", "2 nos", 2, "nos"),
    ("Grease 1 kg", "1", 1, None),
    ("6204 zz", "1 set", 1, "set"),
    ("brg 6206-zz skf", "2", 2, None),
    ("chain 08B-1 (5 ft)", "1", 1, None),
]


def register():
    img = np.full((1100, 850, 3), (232, 236, 238), np.uint8)
    img += rng.integers(0, 10, img.shape, dtype=np.uint8)
    for y in range(160, 1060, 70):
        cv2.line(img, (40, y), (810, y), (205, 180, 160), 1)
    cv2.line(img, (110, 100), (110, 1060), (120, 120, 200), 1)
    cv2.line(img, (620, 100), (620, 1060), (120, 120, 200), 1)
    cv2.putText(img, "STORE REGISTER  Dec", (130, 80), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.3, (70, 50, 40), 2, cv2.LINE_AA)
    for i, (item, qty, *_ ) in enumerate(ROWS):
        y = 150 + 70 * (i + 1) - 18
        cv2.putText(img, f"{i + 1}", (60, y), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.1, (110, 50, 30), 2, cv2.LINE_AA)
        cv2.putText(img, item, (130, y), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.1, (110, 50, 30), 2, cv2.LINE_AA)
        cv2.putText(img, qty, (650, y), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.1, (110, 50, 30), 2, cv2.LINE_AA)
    M = cv2.getRotationMatrix2D((425, 550), 1.8, 1.0)
    img = cv2.warpAffine(img, M, (850, 1100), borderValue=(90, 90, 90))
    p = OUT / "demo-register.jpg"
    cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return p, {"rows": [{"raw": item, "qty": q, "unit": u} for item, _, q, u in ROWS]}


for task, (path, output) in (("markings", markings()), ("register", register())):
    fx = llm.fixture_path(task, path.read_bytes())
    fx.parent.mkdir(parents=True, exist_ok=True)
    fx.write_text(json.dumps({"task": task, "model": None, "source": "synthetic-demo", "image": path.name,
                              "output": output}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path, "->", fx.name)

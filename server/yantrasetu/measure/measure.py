"""Photo measurement on the Yantrasetu ArUco card (SRS ID-11, CA-5).

Card: 180 x 180 mm (fits A4), ArUco DICT_4X4_50 markers 0..3 (20 mm) in the corners:
    0 top-left, 1 top-right, 2 bottom-right, 3 bottom-left. Part goes in the middle.

Pipeline: detect markers -> homography to a top-down mm grid -> segment the part ->
outer contour (OD) and through-hole (bore, ID) -> height correction -> snap to table.

Height correction: the camera looks down from height Z. The outer edge is the top face of
the ring, B mm above the card, so it looks larger by Z / (Z - B). The bore is seen at its
narrowest rim, so it reads close to true. Z comes from the marker size and a typical phone
focal length; each candidate's own width B is used to correct OD before snapping.
Only accuracy measured on real bearings may be quoted (VR-3).
"""

from __future__ import annotations

import cv2
import numpy as np

from ..ident.parsers import bearing_table

CARD_MM = 180.0
MARKER_MM = 20.0
PX_PER_MM = 8.0
DICT = cv2.aruco.DICT_4X4_50
# outer corner order from ArUco: TL, TR, BR, BL of each marker, in card mm
MARKER_ORIGIN = {0: (0, 0), 1: (CARD_MM - MARKER_MM, 0), 2: (CARD_MM - MARKER_MM, CARD_MM - MARKER_MM),
                 3: (0, CARD_MM - MARKER_MM)}
MARKER_NAME = {0: "top-left", 1: "top-right", 2: "bottom-right", 3: "bottom-left"}
FOCAL_EQ_MM = 26.0  # typical phone main camera, 35 mm equivalent
TOL_ID, TOL_OD = 1.0, 1.5


def _detector():
    d = cv2.aruco.getPredefinedDictionary(DICT)
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(d, p)


def card_image(px_per_mm: float = 11.811) -> np.ndarray:
    """Printable card (300 dpi by default). Includes a 100 mm bar to check print scale."""
    size = int(round(CARD_MM * px_per_mm))
    pad = int(round(10 * px_per_mm))
    img = np.full((size + 2 * pad + int(22 * px_per_mm), size + 2 * pad), 255, np.uint8)
    d = cv2.aruco.getPredefinedDictionary(DICT)
    m_px = int(round(MARKER_MM * px_per_mm))
    for mid, (x, y) in MARKER_ORIGIN.items():
        mk = cv2.aruco.generateImageMarker(d, mid, m_px)
        X, Y = pad + int(round(x * px_per_mm)), pad + int(round(y * px_per_mm))
        img[Y:Y + m_px, X:X + m_px] = mk
    a, b = MARKER_MM + 10, CARD_MM - MARKER_MM - 10
    for mm in range(int(a), int(b) + 1, 10):  # light 10 mm grid in the part area
        v = pad + int(round(mm * px_per_mm))
        cv2.line(img, (pad + int(a * px_per_mm), v), (pad + int(b * px_per_mm), v), 225, 1)
        cv2.line(img, (v, pad + int(a * px_per_mm)), (v, pad + int(b * px_per_mm)), 225, 1)
    y0 = size + pad + int(8 * px_per_mm)
    x0 = pad + int(30 * px_per_mm)
    cv2.line(img, (x0, y0), (x0 + int(round(100 * px_per_mm)), y0), 0, 3)
    for k in (0, 100):
        cv2.line(img, (x0 + int(round(k * px_per_mm)), y0 - 15), (x0 + int(round(k * px_per_mm)), y0 + 15), 0, 3)
    cv2.putText(img, "Yantrasetu measuring card. Print at 100%: this bar must be 100 mm.", (pad, y0 + 60),
                cv2.FONT_HERSHEY_SIMPLEX, 1.1, 0, 2, cv2.LINE_AA)
    return img


def _retake(reason: str, quality: dict, **extra) -> dict:
    return {"ok": False, "retake": reason, "quality": quality, **extra}


def measure_image(img: np.ndarray) -> dict:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    corners, ids, _ = _detector().detectMarkers(gray)
    found = {int(i): c.reshape(4, 2) for i, c in zip(ids.ravel(), corners)} if ids is not None else {}
    quality: dict = {"markers": sorted(found)}
    missing = [MARKER_NAME[k] for k in MARKER_ORIGIN if k not in found]
    if missing:
        return _retake("marker_hidden", quality, missing=missing)

    src, dst = [], []
    for mid, (x, y) in MARKER_ORIGIN.items():
        mm = [(x, y), (x + MARKER_MM, y), (x + MARKER_MM, y + MARKER_MM), (x, y + MARKER_MM)]
        src += found[mid].tolist()
        dst += [(u * PX_PER_MM, v * PX_PER_MM) for u, v in mm]
    H, _ = cv2.findHomography(np.float32(src), np.float32(dst), cv2.RANSAC, 3.0)
    if H is None:
        return _retake("tilt", quality)

    # tilt: compare marker side lengths in the photo
    sides = [np.linalg.norm(found[m][0] - found[m][1]) for m in found]
    tilt_ratio = max(sides) / max(1e-6, min(sides))
    quality["tilt_ratio"] = round(float(tilt_ratio), 2)
    if tilt_ratio > 1.5:
        return _retake("tilt", quality)

    # camera height from marker size and a typical focal length
    long_side = max(gray.shape)
    f_px = FOCAL_EQ_MM / 36.0 * long_side
    z_mm = float(np.clip(f_px * MARKER_MM / float(np.mean(sides)), 120, 800))
    quality["z_mm"] = round(z_mm)

    size = int(CARD_MM * PX_PER_MM)
    top = cv2.warpPerspective(gray, H, (size, size), flags=cv2.INTER_LINEAR, borderValue=255)
    lo, hi = int((MARKER_MM + 1) * PX_PER_MM), int((CARD_MM - MARKER_MM - 1) * PX_PER_MM)
    roi = top[lo:hi, lo:hi]

    sharp = float(cv2.Laplacian(top, cv2.CV_64F).var())
    glare = float((roi >= 250).mean())
    quality.update(sharpness=round(sharp, 1), glare=round(glare, 3))
    if sharp < 20:
        return _retake("blur", quality)

    blur = cv2.GaussianBlur(roi, (5, 5), 0)
    _, mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8), iterations=2)
    contours, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return _retake("no_part", quality)
    outer_i = int(np.argmax([cv2.contourArea(c) for c in contours]))
    outer = contours[outer_i]
    x, y, w, h = cv2.boundingRect(outer)
    if x <= 1 or y <= 1 or x + w >= roi.shape[1] - 1 or y + h >= roi.shape[0] - 1:
        return _retake("part_off_centre", quality)
    if cv2.contourArea(outer) < (8 * PX_PER_MM) ** 2:
        return _retake("no_part", quality)
    holes = [contours[i] for i in range(len(contours)) if hier[0][i][3] == outer_i]
    if not holes:
        return _retake("no_bore", quality)
    hole = max(holes, key=cv2.contourArea)

    def diameter(c) -> tuple[float, float]:
        area = cv2.contourArea(c)
        d_area = 2 * np.sqrt(area / np.pi)
        if len(c) >= 5:
            (_, _), (a, b), _ = cv2.fitEllipse(c)
            d_fit = (a + b) / 2
        else:
            d_fit = d_area
        roundness = min(a, b) / max(a, b) if len(c) >= 5 else 1.0
        return float((d_area + d_fit) / 2 / PX_PER_MM), float(roundness)

    od_raw, r_out = diameter(outer)
    id_mm, r_in = diameter(hole)
    quality.update(roundness=round(min(r_out, r_in), 3))
    if min(r_out, r_in) < 0.85:
        return _retake("not_round", quality)

    snaps = snap_with_height(id_mm, od_raw, z_mm)
    best_od = snaps[0]["od_corrected_mm"] if snaps else od_raw
    return {"ok": True, "id_mm": round(id_mm, 2), "od_mm": round(best_od, 2), "od_raw_mm": round(od_raw, 2),
            "quality": quality, "snaps": snaps[:4],
            "note": "Width needs a vernier or a side view; seal type comes from a question."}


def snap_with_height(id_mm: float, od_raw: float, z_mm: float) -> list[dict]:
    out = []
    for row in bearing_table().values():
        if abs(row.d - id_mm) > TOL_ID:
            continue
        od_corr = od_raw * (z_mm - row.B) / z_mm
        if abs(row.D - od_corr) > TOL_OD:
            continue
        out.append({"designation": row.designation, "dims": row.dims, "od_corrected_mm": round(od_corr, 2),
                    "error_mm": round(abs(row.d - id_mm) + abs(row.D - od_corr), 2)})
    return sorted(out, key=lambda r: r["error_mm"])


def measure_photo(path: str) -> dict:
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        return _retake("unreadable", {})
    try:
        return measure_image(img)
    except cv2.error as e:
        return _retake("unreadable", {"error": str(e)[:200]})

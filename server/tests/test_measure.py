"""Photo measurement on synthetic renders (ID-11). Real-bearing accuracy is measured
separately on printed cards (VR-3); these tests only guard the pipeline."""

import cv2
import numpy as np
import pytest

from yantrasetu.ident.parsers import bearing_table
from yantrasetu.measure.measure import CARD_MM, MARKER_MM, MARKER_ORIGIN, measure_image

W, H = 1500, 2000  # portrait phone photo


def render(designation, z_mm=300.0, tilt=0.02, hide=None, seed=0, blur=1):
    rng = np.random.default_rng(seed)
    row = bearing_table()[designation]
    f_px = 26.0 / 36.0 * max(W, H)
    s = f_px / z_mm  # px per mm on the card plane
    card = np.full((H, W), 200, np.uint8)
    ox, oy = (W - CARD_MM * s) / 2, (H - CARD_MM * s) / 2
    cv2.rectangle(card, (int(ox), int(oy)), (int(ox + CARD_MM * s), int(oy + CARD_MM * s)), 250, -1)
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    m_px = int(round(MARKER_MM * s))
    for mid, (x, y) in MARKER_ORIGIN.items():
        if mid == hide:
            continue
        mk = cv2.aruco.generateImageMarker(d, mid, m_px)
        X, Y = int(round(ox + x * s)), int(round(oy + y * s))
        card[Y:Y + m_px, X:X + m_px] = mk
    c = (int(ox + CARD_MM / 2 * s), int(oy + CARD_MM / 2 * s))
    r_out = row.D / 2 * z_mm / (z_mm - row.B) * s  # top face is B above the card
    cv2.circle(card, c, int(round(r_out)), 120, -1, cv2.LINE_AA)
    cv2.circle(card, c, int(round((row.d / 2 + (row.D - row.d) / 4) * s)), 70, -1, cv2.LINE_AA)  # seal face
    cv2.circle(card, c, int(round(row.d / 2 * s)), 250, -1, cv2.LINE_AA)  # bore shows the card
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    j = tilt * W
    dst = np.float32([[j, j * 0.5], [W - j * 0.3, 0], [W, H], [0, H - j * 0.4]])
    img = cv2.warpPerspective(card, cv2.getPerspectiveTransform(src, dst), (W, H), borderValue=180)
    img = cv2.GaussianBlur(img, (2 * blur + 1, 2 * blur + 1), 0)
    img = np.clip(img.astype(np.int16) + rng.integers(-6, 7, img.shape), 0, 255).astype(np.uint8)
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)


@pytest.mark.parametrize("designation", ["6205", "6305", "6004", "6208", "6201", "6310", "6006"])
def test_measure_snaps_to_right_size(designation):
    res = measure_image(render(designation))
    assert res["ok"], res
    assert res["snaps"][0]["designation"] == designation, res
    row = bearing_table()[designation]
    assert abs(res["id_mm"] - row.d) < 0.8


def test_height_correction_matters():
    res = measure_image(render("6305", z_mm=250))
    row = bearing_table()["6305"]
    assert res["od_raw_mm"] - row.D > 2.0  # uncorrected OD would be off by more than the snap tolerance
    assert res["snaps"][0]["designation"] == "6305"


def test_hidden_marker_asks_for_retake():
    res = measure_image(render("6205", hide=0))
    assert not res["ok"] and res["retake"] == "marker_hidden" and res["missing"] == ["top-left"]


def test_blurry_photo_asks_for_retake():
    res = measure_image(render("6205", blur=12))
    assert not res["ok"] and res["retake"] in ("blur", "marker_hidden")

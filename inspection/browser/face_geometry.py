"""Read the physical amber pointer and green wedge of red-face extinguisher dials."""

import cv2
import numpy as np


def delta(a):
    return (a + 180) % 360 - 180


def region_center(im, prior):
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    circles = cv2.HoughCircles(
        gray,
        cv2.HOUGH_GRADIENT,
        1.2,
        4,
        param1=80,
        param2=26,
        minRadius=15,
        maxRadius=48,
    )
    mid = np.array([112, 112])
    centers = (
        []
        if circles is None
        else [np.array(c[:2]) for c in circles[0] if np.linalg.norm(c[:2] - mid) < 40]
    )
    if centers:
        return min(
            centers,
            key=lambda c: np.linalg.norm(c - mid) + 0.5 * np.linalg.norm(c - prior),
        )
    return prior if np.linalg.norm(prior - mid) < 30 else mid


def read_amber(crop, prior):
    im = cv2.resize(crop, (224, 224))
    hub = region_center(im, np.asarray(prior) * 224 / 96)
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    rad = np.arange(20, 105)
    deg = np.arange(360)
    unit = np.stack([np.cos(np.deg2rad(deg)), np.sin(np.deg2rad(deg))], 1)
    pts = hub[None, :, None] + unit[:, :, None] * rad[None, None, :]
    xx = np.clip(np.rint(pts[:, 0]).astype(int), 0, 223)
    yy = np.clip(np.rint(pts[:, 1]).astype(int), 0, 223)
    hh = h[yy, xx]
    ss = s[yy, xx]
    vv = v[yy, xx]
    red = ((hh < 12) | (hh > 165)) & (ss > 70) & (vv > 40)
    red_face = (red[:, 12:49].mean(1) > 0.28).mean() > 0.45
    if not red_face:
        return {"red_substrate": False}
    green = (hh >= 35) & (hh <= 96) & (ss >= 40) & (vv >= 30)
    g = green[:, 22:69].mean(1)
    smooth = lambda a: sum(np.roll(a, i) for i in range(-2, 3)) / 5
    g = smooth(g)
    peak = g.argmax()
    keep = g > max(0.09, g[peak] * 0.28)
    if g[peak] < 0.19:
        return {"red_substrate": True}
    # A brass pointer can occlude the middle of the green sector. Join only
    # small internal gaps bordered by measured green pixels on both sides.
    tiled = np.tile(keep.astype(np.uint8), 3).reshape(1, -1)
    keep = cv2.morphologyEx(tiled, cv2.MORPH_CLOSE, np.ones((1, 11), np.uint8))[
        0, 360:720
    ].astype(bool)
    lo = hi = int(peak)
    while peak - lo < 60 and keep[(lo - 1) % 360]:
        lo -= 1
    while hi - peak < 60 and keep[(hi + 1) % 360]:
        hi += 1
    if not 5 <= hi - lo <= 52:
        return {"red_substrate": True}
    # A thin pointer has coherent radial color and a different color to each side.
    gold = (hh >= 11) & (hh <= 37) & (ss >= 80) & (vv >= 80)
    strength = np.zeros(360)
    best_end = np.zeros(360, int)
    for start in range(5, 45, 3):
        end = start + 20
        shaft = gold[:, start:end].mean(1)
        adjacent = (np.roll(shaft, 10) + np.roll(shaft, -10)) / 2
        score = smooth(shaft) - 0.62 * smooth(adjacent)
        both = score > strength
        best_end[both] = end - 1
        strength = np.maximum(strength, score)
    a = int(strength.argmax())
    near = np.abs(delta(deg - a)) > 23
    competitor = float(strength[near].max())
    margin_score = float(strength[a] - competitor)
    info = {
        "red_substrate": True,
        "shaft_score": round(float(strength[a]), 3),
        "shaft_lead": round(margin_score, 3),
    }
    if strength[a] < 0.44 or margin_score < 0.13:
        return info
    selected = np.where((abs(delta(deg - a)) <= 10) & (strength >= strength[a] * 0.79))[
        0
    ]
    off = np.average(delta(selected - a), weights=strength[selected])
    a_float = a + off
    d = delta(a_float - (lo + hi) / 2)
    m = (hi - lo) / 2 - abs(d)
    state = "inside" if m > 3 else "outside" if m < -3 else "unreadable"

    def p(b, dist):
        return (
            hub + np.array([np.cos(np.deg2rad(b)), np.sin(np.deg2rad(b))]) * dist
        ) / 224

    good_r = rad[22:69][green[peak, 22:69]]
    scale = np.median(good_r) if len(good_r) else 67
    tip_r = rad[best_end[a]]
    info.update(
        state=state,
        margin=round(float(m), 2),
        points=np.array(
            [hub / 224, p(a_float, tip_r), p(lo, scale), p(hi, scale)]
        ).tolist(),
    )
    return info

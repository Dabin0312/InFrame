"""Measure colored pointer and scale independently around a predicted pivot."""

import cv2
import numpy as np


def wrap(a):
    return (a + 180) % 360 - 180


def measure(crop, points):
    im = cv2.resize(crop, (200, 200))
    pts = points * (200 / 96)
    center, tip, l, r = pts
    yy, xx = np.indices((200, 200))
    dist = np.hypot(xx - center[0], yy - center[1])
    angle = np.degrees(np.arctan2(yy - center[1], xx - center[0]))

    def bearing(p):
        return np.degrees(np.arctan2(p[1] - center[1], p[0] - center[0]))

    face = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(face)
    tipang = bearing(tip)
    green_mid = bearing(l) + wrap(bearing(r) - bearing(l)) / 2
    tiplen = np.linalg.norm(tip - center)
    scale = np.mean(np.linalg.norm(pts[2:] - center, axis=1))
    arc = (
        (dist >= 0.77 * scale)
        & (dist <= 1.22 * scale)
        & (np.abs(wrap(angle - green_mid)) <= 38)
    )
    g = (h >= 36) & (h <= 97) & (s >= 48) & (v >= 33) & arc
    gold = (
        (h >= 12)
        & (h <= 36)
        & (s >= 93)
        & (v >= 80)
        & (dist >= 0.63 * tiplen)
        & (dist <= 1.12 * tiplen)
        & (abs(wrap(angle - tipang)) <= 30)
    )
    red = ((h < 12) | (h > 164)) & (s >= 75) & (v >= 55) & (dist < 1.4 * scale)
    red_face = red.sum() / max(1, (dist < 1.4 * scale).sum()) > 0.19

    def median_angle(mask, base):
        return base + float(np.median(wrap(angle[mask] - base)))

    info = {"red_face": bool(red_face)}
    if g.sum() < 16 or gold.sum() < 14:
        return info
    tip_dev = wrap(angle[gold] - tipang)
    disp = float(np.percentile(tip_dev, 85) - np.percentile(tip_dev, 15))
    if disp > 16 or np.quantile(dist[gold], 0.9) - np.quantile(dist[gold], 0.1) < 3:
        return info
    ori = median_angle(gold, tipang)
    lo, hi = np.percentile(wrap(angle[g] - green_mid), [3, 97])
    margin = float(min(wrap(ori - green_mid) - lo, hi - wrap(ori - green_mid)))
    if not 4 < hi - lo < 57:
        return info
    return dict(
        info,
        angular_margin=round(margin, 2),
        amber_angle=round(float(ori), 2),
        band_angles=[round(float(green_mid + lo), 2), round(float(green_mid + hi), 2)],
        amber_spread=round(disp, 2),
    )

"""Photometric reading of white-faced red/green, dark-pointer gauges.
All classification inputs are pixels. Unknown dial families fail closed.
"""

import cv2
import numpy as np


def green_mask(bgr):
    h, s, v = cv2.split(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV))
    return ((h >= 40) & (h <= 93) & (s >= 58) & (v >= 38)).astype("uint8")


def circle_candidates(bgr):
    """Estimate face boxes from native RGB, including close-up images."""
    h, w = bgr.shape[:2]
    ratio = min(1.0, 720 / max(h, w))
    small = cv2.resize(bgr, None, fx=ratio, fy=ratio) if ratio < 1 else bgr
    green = green_mask(small)
    boxes = []
    for contour in cv2.findContours(green, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[
        0
    ]:
        x, y, gw, gh = cv2.boundingRect(contour)
        if gw < 4 or gh < 2 or cv2.contourArea(contour) < 7:
            continue
        # A green sector is only a proposal. Verify circular structure and the pointer afterwards.
        d = max(gw * 4.5, gh * 5.2, 24)
        xx = max(0, int(x + gw / 2 - d * 0.82))
        yy = max(0, int(y + gh / 2 - d * 0.43))
        endx = min(small.shape[1], int(x + gw / 2 + d * 0.82))
        endy = min(small.shape[0], int(y + gh / 2 + d * 1.24))
        roi = small[yy:endy, xx:endx]
        if min(roi.shape[:2]) < 20:
            continue
        circles = cv2.HoughCircles(
            cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY),
            cv2.HOUGH_GRADIENT,
            1.2,
            max(8, int(d * 0.20)),
            param1=90,
            param2=24,
            minRadius=max(8, int(d * 0.20)),
            maxRadius=max(10, int(d * 0.82)),
        )
        if circles is None:
            continue
        for cx, cy, r in circles[0][:4]:
            cx += xx
            cy += yy
            if (
                abs(cx - x - gw / 2) > r * 0.72
                or not -0.23 * r < cy - y - gh / 2 < r * 0.94
            ):
                continue
            boxes.append(
                [
                    int((cx - r) / ratio),
                    int((cy - r) / ratio),
                    int((cx + r) / ratio),
                    int((cy + r) / ratio),
                ]
            )
    return boxes


def _read_upright(bgr):
    def reject(reason):
        return dict(state="unreadable", reason=reason, quality=0.0)

    if min(bgr.shape[:2]) < 29:
        return reject("too_few_native_pixels")
    h, w = bgr.shape[:2]
    if max(w / h, h / w) > 2:
        return reject("oblique")
    im = cv2.resize(bgr, (120, 120), interpolation=cv2.INTER_LINEAR)
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g = green_mask(im).astype(bool)
    red = (
        ((hsv[:, :, 0] < 13) | (hsv[:, :, 0] > 164))
        & (hsv[:, :, 1] > 73)
        & (hsv[:, :, 2] > 45)
    )
    yellow = (
        (hsv[:, :, 0] >= 17)
        & (hsv[:, :, 0] <= 36)
        & (hsv[:, :, 1] > 72)
        & (hsv[:, :, 2] > 60)
    )
    red = red | yellow
    yy, xx = np.indices((120, 120))
    core = ((xx - 60) / 51) ** 2 + ((yy - 60) / 48) ** 2 < 1
    white = (hsv[:, :, 1] < 77) & (
        gray > max(67, float(np.percentile(gray[core], 66)) * 0.86)
    )
    if (white & core).sum() / core.sum() < 0.23:
        return reject("unsupported_or_obscured_face")
    if (g & core).sum() < 28 or (red & core).sum() < 50:
        return reject("scale_not_resolved")
    # Cast candidate rays from plausible pivot locations. Compare a dark line against both
    # flanks along its length. Printed ticks and the edge of a color band rarely pass both.
    a = np.deg2rad(np.arange(-169, -10, 2, dtype=np.float32))[None, :, None]
    cx, cy = np.meshgrid(np.arange(43, 78, 3), np.arange(51, 99, 3))
    cx = cx.reshape(-1, 1, 1)
    cy = cy.reshape(-1, 1, 1)
    ca, sa = np.cos(a), np.sin(a)
    rs = np.arange(8, 71, 2)[None, None, :]
    x = cx + ca * rs
    y = cy + sa * rs

    def pick(arr, u, v):
        return arr[
            np.clip(np.rint(v).astype(np.int32), 0, 119),
            np.clip(np.rint(u).astype(np.int32), 0, 119),
        ]

    # Smooth before radial sampling to reduce single-pixel ringing on compressed photos.
    smooth = cv2.GaussianBlur(gray, (3, 3), 0.7)
    mid = pick(smooth, x, y)
    left = pick(smooth, x + sa * 4, y - ca * 4)
    right = pick(smooth, x - sa * 4, y + ca * 4)
    contrast = np.minimum(left - mid, right - mid)
    band = (
        pick(g, x + sa * 3, y - ca * 3)
        | pick(red, x + sa * 3, y - ca * 3)
        | pick(g, x - sa * 3, y + ca * 3)
        | pick(red, x - sa * 3, y + ca * 3)
    )
    hits = band & (rs >= 20) & (y > 4) & (x > 4) & (x < 116)
    has = hits.any(2)
    end = hits.argmax(2)
    span = rs <= (rs.reshape(-1)[end] + 7)[:, :, None]
    score = (np.clip(contrast, 0, 110) * span).sum(2) / span.sum(2)
    support = ((contrast > 16) & span).sum(2) / span.sum(2)
    score = np.where(has & (rs.reshape(-1)[end] > 22) & (support > 0.62), score, 0)
    i, j = np.unravel_index(score.argmax(), score.shape)
    if score[i, j] < 28:
        return reject("needle_not_resolved")
    k = end[i, j]
    k1 = max(0, k - 1)
    k2 = min(len(rs.ravel()), k + 7)
    sx = x[i, j, k1:k2]
    sy = y[i, j, k1:k2]
    s = sa[0, j, 0]
    c = ca[0, j, 0]
    greens = []
    reds = []
    for off in (-3, -2, 2, 3):
        greens.extend(pick(g, sx + s * off, sy - c * off))
        reds.extend(pick(red, sx + s * off, sy - c * off))
    ng, nr = sum(greens), sum(reds)
    if max(ng, nr) < 8 or min(ng, nr) > max(ng, nr) * 0.38:
        return reject("scale_boundary_or_glare")
    return dict(
        state="inside" if ng > nr else "outside",
        reason="pointer_and_colored_band",
        quality=round(float(score[i, j]), 2),
        pivot=[round(float(cx[i, 0, 0]) / 120, 3), round(float(cy[i, 0, 0]) / 120, 3)],
        tip=[round(float(x[i, j, k]) / 120, 3), round(float(y[i, j, k]) / 120, 3)],
    )


def read_crop(bgr):
    if min(bgr.shape[:2]) < 29:
        return dict(state="unreadable", reason="too_few_native_pixels", quality=0.0)
    if max(bgr.shape[:2]) / min(bgr.shape[:2]) > 2:
        return dict(state="unreadable", reason="oblique", quality=0.0)
    im = cv2.resize(bgr, (120, 120))
    g = green_mask(im)
    yy, xx = np.indices(g.shape)
    keep = (g > 0) & ((xx - 60) ** 2 + (yy - 60) ** 2 < 53**2)
    if keep.sum() < 20:
        return dict(state="unreadable", reason="scale_not_resolved", quality=0.0)
    dx = float(np.mean(xx[keep]) - 60)
    dy = float(np.mean(yy[keep]) - 60)
    if np.hypot(dx, dy) < 7:
        return dict(state="unreadable", reason="ambiguous_green_sector", quality=0.0)
    roll = np.degrees(np.arctan2(dy, dx)) + 90
    affine = cv2.getRotationMatrix2D((60, 60), roll, 1.0)
    normalized = cv2.warpAffine(im, affine, (120, 120), borderMode=cv2.BORDER_REPLICATE)
    result = _read_upright(normalized)
    if "pivot" in result:
        inverse = cv2.invertAffineTransform(affine)
        for key in ("pivot", "tip"):
            x, y = result[key]
            pt = inverse @ np.array([x * 120, y * 120, 1.0])
            result[key] = [round(float(v / 120), 3) for v in pt]
    return result

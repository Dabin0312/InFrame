"""ONNX port of the released PoseReader. Each warp is inferred separately in WASM."""
import cv2
import numpy as np
from angular import measure
from face_geometry import read_amber

net = cv2.dnn.readNetFromONNX("dial-landmarks.onnx")

def signed(a):
    return (a + 180) % 360 - 180


def angle(p, q):
    v = q - p
    return np.rad2deg(np.arctan2(v[..., 1], v[..., 0]))


def inspect_region(image, box, confidence):
    box = np.asarray(box, dtype=int)
    x, y, X, Y = box
    dw, dh = X - x, Y - y
    if min(dw, dh) < 25:
        return {
            "state": "unreadable",
            "reason": "dial_too_small",
            "box": box.tolist(),
        }
    crop = cv2.resize(image[y:Y, x:X], (96, 96))
    mats = []
    warps = []
    for theta in range(0, 360, 45):
        for flip in (False, True):
            m = cv2.getRotationMatrix2D((47.5, 47.5), theta, 0.94)
            if flip:
                m[0] *= -1
                m[0, 2] += 95
            mats.append(m)
            warps.append(
                cv2.warpAffine(crop, m, (96, 96), borderMode=cv2.BORDER_REPLICATE)
            )
    pts, peaks = [], []
    for warp in warps:
        net.setInput(cv2.dnn.blobFromImage(warp, 1 / 255.0, swapRB=False))
        heat = net.forward()[0]
        locations, confidences = [], []
        for channel in heat:
            row, col = np.unravel_index(np.argmax(channel), channel.shape)
            exp = np.exp(channel - channel[row, col])
            confidences.append(1.0 / exp.sum())
            ymin, xmin = max(0, row-3), max(0, col-3)
            patch = exp[ymin:row+4, xmin:col+4]
            yy, xx = np.indices(patch.shape)
            locations.append([2*((patch*xx).sum()/patch.sum()+xmin),
                              2*((patch*yy).sum()/patch.sum()+ymin)])
        pts.append(locations)
        peaks.append(confidences)
    pts, peaks = np.asarray(pts), np.asarray(peaks)
    pts = np.stack(
        [(arr - m[:, 2]) @ np.linalg.inv(m[:, :2]).T for arr, m in zip(pts, mats)]
    )
    origin = pts[:, 0]
    tip = pts[:, 1]
    a = angle(origin, tip)
    b = angle(origin, pts[:, 2])
    c = angle(origin, pts[:, 3])
    mid = b + signed(c - b) / 2
    half = np.abs(signed(c - b)) / 2
    green_center = np.rad2deg(np.angle(np.exp(1j * np.deg2rad(mid)).mean()))
    swap = signed(b - green_center) > signed(c - green_center)
    pts[swap, 2:] = pts[swap, 2:][:, ::-1]
    marks = np.median(pts, axis=0)
    # Independent pixel support for the predicted green sector.
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    yy, xx = np.indices((96, 96))
    v = np.stack([xx - marks[0, 0], yy - marks[0, 1]], -1)
    rad = np.linalg.norm(v, axis=-1)
    theta = np.degrees(np.arctan2(v[:, :, 1], v[:, :, 0]))
    ref = np.mean(np.linalg.norm(marks[2:] - marks[0], axis=1))
    within = (
        (np.abs(signed(theta - green_center)) < max(4, np.median(half) * 0.95))
        & (rad > ref * 0.81)
        & (rad < ref * 1.19)
    )
    green = (
        (hsv[:, :, 0] >= 33)
        & (hsv[:, :, 0] <= 97)
        & (hsv[:, :, 1] >= 39)
        & (hsv[:, :, 2] >= 28)
    )
    green_support = float(green[within].mean()) if within.any() else 0.0
    margins = half - np.abs(signed(a - mid))
    scatter = float(np.quantile(np.linalg.norm(pts[:, 1] - marks[1], axis=1), 0.8))
    med = float(np.median(margins))
    result = {
        "state": "unreadable",
        "reason": "pointer_or_band_uncertain",
        "box": box.tolist(),
        "points": np.round(marks * np.array([dw, dh]) / 96 + [x, y], 2).tolist(),
        "tip_scatter": round(scatter, 2),
        "green_support": round(green_support, 3),
        "margin_deg": round(med, 2),
        "margin_q": np.round(np.quantile(margins, [0.1, 0.9]), 2).tolist(),
        "peak": round(float(np.median(peaks[:, 1])), 3),
        "det_conf": round(float(confidence), 3),
    }
    if (
        green_support >= 0.20
        and scatter <= 5
        and np.linalg.norm(marks[1] - marks[0]) > 12
        and np.median(half) > 3
    ):
        if np.quantile(margins, 0.10) > 2:
            result.update(state="inside", reason="pointer_inside_green")
        if np.quantile(margins, 0.90) < -3:
            result.update(state="outside", reason="pointer_outside_green")
    photo = measure(image[y:Y, x:X], marks)
    result.update(photo)
    margin = photo.get("angular_margin")
    if photo["red_face"] and result["state"] == "inside":
        if margin is None or margin < 2:
            result.update(
                state="unreadable", reason="brass_tip_not_confirmed_inside"
            )
    if (
        margin is not None
        and green_support > 0.30
        and scatter < 4
        and photo["amber_spread"] < 14
    ):
        if (
            margin > 3
            and np.median(margins) > 0
            and (photo["red_face"] or abs(np.median(margins) - margin) < 14)
        ):
            result.update(state="inside", reason="amber_tip_inside_observed_band")
        elif margin < -3 and photo["red_face"] and med < 16:
            result.update(state="outside", reason="amber_tip_outside_observed_band")
    # Compare a separate measurement of the physical shaft against the pose output.
    physical = read_amber(image[y:Y, x:X], marks[0])
    result["sector_check"] = {k: v for k, v in physical.items() if k != "points"}
    corroborates = physical.get("state") == result["state"]
    if physical.get("state") in ("inside", "outside"):
        strong = abs(physical["margin"]) >= 4 and physical["shaft_lead"] > 0.24
        if corroborates or (strong and result["state"] == "unreadable"):
            result.update(
                state=physical["state"],
                reason="measured_shaft_and_sector",
                points=np.round(
                    np.asarray(physical["points"]) * [dw, dh] + [x, y], 2
                ).tolist(),
            )
        elif strong and not corroborates and result["state"] != "unreadable":
            result.update(
                state="unreadable", reason="independent_measurements_disagree"
            )
    elif (
        not physical["red_substrate"]
        and result["reason"] == "brass_tip_not_confirmed_inside"
    ):
        if (
            np.quantile(margins, 0.10) > 3
            and green_support >= 0.45
            and scatter <= 3
            and margin is None
        ):
            result.update(state="inside", reason="dark_pointer_inside_green")
    return result

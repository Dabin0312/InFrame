"""Pressure-only inspection of a registered extinguisher at one camera stop.

Use the reader's native pixel evidence. Rectify reliable rim ellipses for an
independent boundary check; weaker readings need agreement across fresh frames.
"""
import math
from itertools import combinations

import cv2
import numpy as np


def band_margin(vectors):
    """Signed angle to the nearest end of the marked (short) operating arc."""
    tip, low, high = np.arctan2(vectors[:, 1], vectors[:, 0])
    wrap = lambda a: (a + np.pi) % (2 * np.pi) - np.pi
    half = wrap(high - low) / 2
    return math.degrees(abs(half) - abs(wrap(tip - (low + half))))


def needle_offset(vectors):
    tip, low, high = np.arctan2(vectors[:, 1], vectors[:, 0])
    arc = math.remainder(high-low, 2*math.pi)
    return math.degrees(math.remainder(tip-low-arc/2, 2*math.pi)) * (1 if arc>=0 else -1)


def rim_transform(image, box, pivot, scale):
    x, y, right, bottom = map(int, box)
    roi = image[y:bottom, x:right]
    if min(roi.shape[:2], default=0) < 20:
        return None
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0), 40, 110)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    best = None
    for contour in contours:
        if len(contour) < 20:
            continue
        (cx, cy), (w, h), angle = cv2.fitEllipse(contour)
        if min(w, h) < 1.8 * scale or max(w, h) > 4.3 * scale or min(w, h) < .48 * max(w, h):
            continue
        if np.linalg.norm(pivot - [x + cx, y + cy]) > .45 * scale:
            continue
        if min(cx, cy) < .28 * min(w, h):
            continue
        rad = math.radians(angle)
        axes = np.array([[math.cos(rad), math.sin(rad)], [-math.sin(rad), math.cos(rad)]])
        transform = axes / np.array([[w / 2], [h / 2]])
        coords = (contour[:, 0, :] - [cx, cy]) @ transform.T
        residual = np.abs(np.linalg.norm(coords, axis=1) - 1)
        on_rim = coords[residual < .075]
        if len(on_rim) < 20 or np.quantile(residual, .75) > .085:
            continue
        bins = np.floor((np.arctan2(on_rim[:, 1], on_rim[:, 0]) + np.pi) * 12 / (2*np.pi)).astype(int) % 12
        coverage = len(np.unique(bins))
        if coverage < 10:
            continue
        score = coverage - float(np.mean(residual))
        if best is None or score > best[0]:
            best = score, transform
    return best[1] if best else None


def measure(image, reading):
    state = reading.get('state')
    cues = reading.get('pixel_evidence') or {}
    if state not in ('inside', 'outside') or not (cues.get('needle_supported') and cues.get('band_supported')):
        return {'eligible': False, 'reason': reading.get('reason', 'missing_cues')}
    points = np.asarray(reading.get('points'), dtype=float)
    if points.shape != (4, 2) or not np.isfinite(points).all() or not reading.get('box'):
        return {'eligible': False, 'reason': 'missing_landmarks'}
    vectors = points[1:] - points[0]
    radius = np.linalg.norm(vectors, axis=1)
    if min(radius) < 2:
        return {'eligible': False, 'reason': 'small_landmarks'}
    margins = [band_margin(vectors)]
    transform = rim_transform(image, reading['box'], points[0], np.mean(radius[1:]))
    if transform is not None:
        margins.append(band_margin(vectors @ transform.T))
    signed = min(v if state == 'inside' else -v for v in margins)
    # Two pixels of endpoint uncertainty consume a larger angle on small gauges.
    uncertainty = max(3., math.degrees(math.atan2(2, min(radius))))
    return dict(eligible=bool(signed > uncertainty), single=bool(transform is not None and signed > 2*uncertainty),
                state=state, pointer_offset_deg=round(needle_offset(vectors), 2), raw_deg=round(margins[0], 2), rectified_deg=round(margins[-1], 2) if transform is not None else None,
                boundary_clearance_deg=round(signed, 2), uncertainty_deg=round(uncertainty, 2),
                reason='clear' if signed > uncertainty else 'near_or_across_boundary')


def station_decision(rows):
    """Rows are time-ordered independent exposures of the same registered asset."""
    if any(row['reading'].get('reason')=='ambiguous_asset' for row in rows):
        return 'review', [], 'ambiguous_asset'
    states = {row['reading']['state'] for row in rows if row['reading']['state'] in ('inside', 'outside')}
    if len(states) > 1:
        return 'review', [], 'conflicting_frames'
    unique = {}
    for i, row in enumerate(rows):
        if row['geometry'].get('eligible'):
            unique.setdefault(row['frame_hash'], i)
    votes = list(unique.values())
    if votes and rows[votes[0]]['geometry'].get('single'):
        return rows[votes[0]]['reading']['state'], [votes[0]], 'clear_single'
    for i, j in combinations(votes, 2):
        a = np.asarray(rows[i]['reading']['box'], dtype=float)
        b = np.asarray(rows[j]['reading']['box'], dtype=float)
        intersection = np.maximum(0, np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2])).prod()
        union = (a[2:] - a[:2]).prod() + (b[2:] - b[:2]).prod() - intersection
        angle_delta = abs(math.remainder(rows[j]['geometry']['pointer_offset_deg'] -
                                         rows[i]['geometry']['pointer_offset_deg'], 360))
        tolerance = rows[i]['geometry']['uncertainty_deg'] + rows[j]['geometry']['uncertainty_deg']
        if (union > 0 and intersection/union >= .45 and angle_delta <= tolerance
                and rows[j]['time'] - rows[i]['time'] >= .15):
            return rows[i]['reading']['state'], [i, j], 'station_agreement'
    return 'review', [], 'insufficient_evidence'

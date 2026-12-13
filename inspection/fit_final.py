"""Train a heatmap head with real landmarks, synthetic dials and a frozen SigLIP encoder."""

import json, sys, math
from pathlib import Path
import cv2, numpy as np, torch
from torch import nn
from torch.nn import functional as F
from foundation import GaugeFeatures

from dial_landmarks import DialLandmarks


def get_examples():
    v2 = Path("../../pressure-v2/train")
    boxes = json.loads((v2 / "boxes.json").read_text())
    boxes.update(json.loads((v2 / "overrides.json").read_text()))
    rows = {r["id"]: r for r in json.load(open("diagnosis.json"))}
    items = []
    for line in (v2 / "landmarks.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        name, *xy = line.split()
        x, y, X, Y = boxes[name]
        im = cv2.imread(str(v2.parent / "originals/dev" / name))[y:Y, x:X]
        items.append((cv2.resize(im, (256, 256)), np.float32(xy).reshape(4, 2) / 100))
    for line in Path("supervision.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        name, *xy = line.split()
        r = rows[name]
        x, y, X, Y = r["prior"]["box"]
        im = cv2.imread(str(Path(r["folder"]) / r["file"]))[y:Y, x:X]
        items.append((cv2.resize(im, (256, 256)), np.float32(xy).reshape(4, 2) / 100))
    field = {r["id"]: r for r in json.load(open("field-inputs.json"))}
    priors = {r["id"]: r["before"] for r in json.load(open("field-result.json"))}
    for line in Path("field-landmarks.txt").read_text().splitlines():
        name, *xy = line.split()
        r = field[name]
        x, y, X, Y = priors[name]["box"]
        crop = cv2.imread(str(Path(r["folder"]) / r["file"]))[y:Y, x:X]
        items.append((cv2.resize(crop, (256, 256)), np.float32(xy).reshape(4, 2) / 100))
    return items


def generate(rng):
    size = 256
    im = np.zeros((size, size, 3), np.uint8)
    base = int(rng.choice([70, 200, 210, 215]))
    im[:] = rng.integers(20, 210, 3)
    red = rng.random() < 0.48
    mid = (128, 128)
    cv2.circle(im, mid, 121, (112, 110, 105), -1)
    cv2.circle(im, mid, 113, (42, 46, 160) if red else (base, base + 2, base + 8), -1)
    if not red and rng.random() < 0.45:
        cv2.circle(im, mid, 113, (32, 164, 194), -1)
    c = np.array([128.0, rng.uniform(115, 163)])
    R = rng.uniform(65, 89)
    a = rng.uniform(-120, -65)
    span = rng.uniform(9, 24)
    angle = a + rng.uniform(-65, 65)

    def pt(t, r):
        return c + r * np.array([np.cos(np.deg2rad(t)), np.sin(np.deg2rad(t))])

    def pix(p):
        return tuple(np.int32(np.rint(p)))

    colors = (
        [(34, 34, 168), (65, 145, 65), (43, 45, 180)]
        if rng.random() < 0.5
        else [(39, 146, 166), (58, 129, 55), (44, 44, 180)]
    )
    for (lo, hi), col in zip(
        [(a - 68, a - span), (a - span, a + span), (a + span, a + 68)], colors
    ):
        poly = [pt(i, R + 10) for i in np.linspace(lo, hi, 22)] + [
            pt(i, R - 13) for i in np.linspace(hi, lo, 22)
        ]
        cv2.fillPoly(im, [np.int32(poly)], col, cv2.LINE_AA)
    for t in np.arange(a - 65, a + 65, 12):
        cv2.line(im, pix(pt(t, R + 4)), pix(pt(t, R + 11)), (40, 43, 45), 2)
        if rng.random() < 0.5:
            cv2.putText(
                im,
                str(rng.integers(0, 40)),
                pix(pt(t, R - 19)),
                0,
                0.28,
                (82, 86, 83),
                1,
            )
    end = pt(angle, R * rng.uniform(0.74, 1.05))
    wid = rng.uniform(2, 9)
    color = (
        (35, 173, 232)
        if red
        else [(33, 33, 33), (18, 55, 223), (62, 165, 214), (83, 91, 92)][
            rng.integers(4)
        ]
    )
    cv2.fillConvexPoly(
        im,
        np.int32([pt(angle + 90, wid), end, pt(angle - 90, wid)]),
        color,
        cv2.LINE_AA,
    )
    hub = int(rng.uniform(18, 42) if red or rng.random() < 0.6 else rng.uniform(5, 17))
    cv2.circle(im, pix(c), hub, (99, 104, 107), -1, cv2.LINE_AA)
    for rr in range(4, hub, 4):
        cv2.circle(im, pix(c), rr, (133, 141, 144), 1)
    return im, np.float32([c, end, pt(a - span, R), pt(a + span, R)]) / size


def augment(rng, im, points):
    im = im.copy()
    size = im.shape[0]
    center = size * 0.5
    m = cv2.getRotationMatrix2D(
        (center, center), rng.uniform(-180, 180), rng.uniform(0.81, 1.11)
    )
    if rng.random() < 0.5:
        m[0] *= -1
        m[0, 2] += size
    m[0] *= rng.uniform(0.85, 1.12)
    m[:, 2] += rng.uniform(-0.045, 0.045, 2) * size
    p = (points * size) @ m[:, :2].T + m[:, 2]
    im = cv2.warpAffine(im, m, (size, size), borderMode=cv2.BORDER_REPLICATE)
    im = np.clip(
        im.astype(np.float32) * rng.uniform(0.72, 1.23, 3) * rng.uniform(0.64, 1.3)
        + rng.uniform(-8, 18),
        0,
        255,
    )
    k = int(rng.integers(45, 232))
    im = cv2.resize(cv2.resize(im.astype(np.uint8), (k, k)), (512, 512))
    return im[:, :, ::-1].copy(), p / size


def train():
    torch.manual_seed(1907)
    rng = np.random.default_rng(1907)
    net = GaugeFeatures("../model")
    items = get_examples()
    head = DialLandmarks().cuda()
    # Store a compact CPU feature bank. No benchmark labels enter the fit.
    xs = []
    ys = []
    batch = 6
    for t in range(380):
        ims = []
        ps = []
        for i in range(batch):
            im, p = (
                generate(rng)
                if rng.random() < 0.30
                else items[rng.integers(len(items))]
            )
            a, b = augment(rng, im, p)
            ims.append(a)
            ps.append(b)
        pixels = (
            torch.as_tensor(np.stack(ims), device="cuda").permute(0, 3, 1, 2).float()
            / 127.5
            - 1
        )
        with torch.inference_mode(), torch.autocast("cuda"):
            feat = net.encoder(pixel_values=pixels).last_hidden_state
        xs.append(feat.half().cpu())
        ys.append(torch.tensor(np.array(ps), dtype=torch.float32))
        if t % 40 == 0:
            print("encoded", t * batch, flush=True)
    x = torch.cat(xs)
    y = torch.cat(ys)
    del xs
    opt = torch.optim.AdamW(head.parameters(), lr=0.0006)
    steps = 1500
    sch = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=0.0006, total_steps=steps, pct_start=0.1
    )
    g = (torch.arange(32, device="cuda") + 0.5) / 32
    xx = g[None, None, None, :]
    yy = g[None, None, :, None]
    for t in range(steps):
        idx = torch.randint(len(y), (24,))
        p = y[idx].cuda()
        target = torch.exp(
            -((xx - p[:, :, 0, None, None]) ** 2 + (yy - p[:, :, 1, None, None]) ** 2)
            / (2 * (0.033) ** 2)
        ).flatten(2)
        target = target / target.sum(-1, keepdim=True).clamp_min(1e-9)
        logp = head(x[idx].cuda().float()).flatten(2).log_softmax(2)
        a = -(target * logp).sum(2)
        b = -(target[:, [3, 2]] * logp[:, 2:]).sum((1, 2))
        loss = (a[:, :2].sum(1) + torch.minimum(a[:, 2:].sum(1), b)).mean() / 4
        opt.zero_grad()
        loss.backward()
        opt.step()
        sch.step()
    torch.save(head.eval().state_dict(), "dial-head-final.pt")
    print("saved", len(items), len(y), flush=True)


if __name__ == "__main__":
    train()

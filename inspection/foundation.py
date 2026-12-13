"""Adapt the published Open Gauge Reader heads to InFrame's detector crop on CUDA."""

import json
import sys
from pathlib import Path
import cv2
import numpy as np
import torch
from PIL import Image
from safetensors import safe_open
from transformers.models.idefics3.configuration_idefics3 import Idefics3VisionConfig
from transformers.models.idefics3.modeling_idefics3 import Idefics3VisionTransformer


class GaugeFeatures:
    def __init__(self, root, device="cuda"):
        root = Path(root)
        sys.path.insert(0, str(root / "vendor" / "reader"))
        from torch_heads import Head

        config = Idefics3VisionConfig(
            **json.loads((root / "smol.json").read_text())["vision_config"]
        )
        config._attn_implementation = "eager"
        self.encoder = Idefics3VisionTransformer(config)
        prefix = "model.vision_model."
        with safe_open(str(root / "smol.safetensors"), framework="pt") as f:
            state = {
                k[len(prefix) :]: f.get_tensor(k)
                for k in f.keys()
                if k.startswith(prefix)
            }
        self.encoder.load_state_dict(state, strict=True)
        self.encoder.to(device).eval()
        self.device = device
        self.keys = Head(points=4)
        self.keys.load_weights(str(root / "vendor" / "weights" / "points4.safetensors"))
        self.keys.to(device).eval()

    def load_landmarks(self, weight):
        from dial_landmarks import DialLandmarks

        net = DialLandmarks().to(self.device)
        net.load_state_dict(torch.load(str(weight), map_location=self.device))
        return net.eval()

    @torch.inference_mode()
    def measure(self, image, box):
        im = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        x, y, X, Y = box
        w, h = X - x, Y - y
        cx = (X + x) / 2
        cy = (Y + y) / 2
        crops = []
        boxes = []
        # Five perturbed detector windows in native pixels. Coordinates are mapped back before voting.
        for scale, dx, dy in [
            (1, 0, 0),
            (0.9, -0.025, 0),
            (1.1, 0.025, 0),
            (0.95, 0, 0.03),
            (1.05, 0, -0.03),
        ]:
            left = round(cx + dx * w - w * scale / 2)
            top = round(cy + dy * h - h * scale / 2)
            bb = (
                left,
                top,
                round(cx + dx * w + w * scale / 2),
                round(cy + dy * h + h * scale / 2),
            )
            boxes.append(bb)
            crops.append(
                np.asarray(im.crop(bb).resize((512, 512), Image.Resampling.LANCZOS))
            )
        pixels = (
            torch.from_numpy(np.stack(crops))
            .to(self.device)
            .permute(0, 3, 1, 2)
            .float()
            / 127.5
            - 1
        )
        with torch.autocast(
            device_type=self.device.split(":")[0],
            enabled=self.device.startswith("cuda"),
        ):
            features = self.encoder(pixel_values=pixels).last_hidden_state
        feat = features.half().float()
        key = self.keys(feat).detach().cpu().numpy()
        return (
            np.array(boxes),
            key,
            [self.landmark_positions(model(feat)) for model in self.heads],
        )

    def landmark_positions(self, logits):
        heat = logits.flatten(2)
        idx = heat.argmax(2)
        axis = torch.arange(32, device=self.device)
        dx = axis[None, None, None, :] - (idx % 32)[:, :, None, None]
        dy = axis[None, None, :, None] - (idx // 32)[:, :, None, None]
        select = heat.reshape(-1, 4, 32, 32).masked_fill(
            (dx.abs() > 3) | (dy.abs() > 3), -torch.inf
        )
        prob = select.flatten(2).softmax(-1).reshape_as(select)
        marks = (
            torch.stack(
                [
                    idx % 32 + 0.5 + (prob * dx).sum((2, 3)),
                    idx // 32 + 0.5 + (prob * dy).sum((2, 3)),
                ],
                2,
            )
            / 32
        )
        return marks.cpu().numpy()

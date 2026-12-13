import torch
from torch import nn


class DialLandmarks(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Conv2d(768, 128, 1),
            nn.GroupNorm(8, 128),
            nn.GELU(),
            nn.Conv2d(128, 96, 3, padding=1),
            nn.GroupNorm(8, 96),
            nn.GELU(),
            nn.Conv2d(96, 4, 1),
        )

    def forward(self, tokens):
        return self.layers(tokens.transpose(1, 2).reshape(-1, 768, 32, 32))

from __future__ import annotations

import torch
from torch import nn


class TinyScreenClickModel(nn.Module):
    def __init__(self, vocab_size: int = 128, text_dim: int = 32) -> None:
        super().__init__()
        self.vision = nn.Sequential(
            nn.Conv2d(3, 16, 5, stride=2, padding=2),
            nn.ReLU(),
            nn.Conv2d(16, 32, 3, stride=2, padding=1),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d((7, 7)),
        )
        self.text = nn.Embedding(vocab_size, text_dim)
        self.head = nn.Sequential(
            nn.Linear(32 * 7 * 7 + text_dim, 128),
            nn.ReLU(),
            nn.Linear(128, 2),
            nn.Sigmoid(),
        )

    def forward(self, screen: torch.Tensor, text_tokens: torch.Tensor) -> torch.Tensor:
        visual = self.vision(screen).flatten(1)
        language = self.text(text_tokens).mean(dim=1)
        return self.head(torch.cat((visual, language), dim=1))

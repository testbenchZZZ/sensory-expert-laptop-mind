from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, Dataset

from .model import TinyScreenClickModel


def goal_tokens(goal: str, length: int = 24) -> list[int]:
    values = [min(ord(char) % 128, 127) for char in goal.lower()][:length]
    return values + [0] * (length - len(values))


class DemoDataset(Dataset):
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        manifest = directory / "demonstrations.jsonl"
        rows = []
        for line_number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{manifest}:{line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{manifest}:{line_number}: expected a JSON object")
            screen_name = row.get("screen")
            if not isinstance(screen_name, str) or Path(screen_name).name != screen_name:
                raise ValueError(f"{manifest}:{line_number}: screen must be a filename in the demo directory")
            screenshot_path = directory / screen_name
            if not screenshot_path.is_file():
                raise ValueError(f"{manifest}:{line_number}: screenshot {screen_name!r} does not exist")
            session_id = row.get("session_id")
            if not isinstance(session_id, str) or not session_id.strip():
                raise ValueError(f"{manifest}:{line_number}: session_id is required; re-record this demonstration")
            if not isinstance(row.get("goal"), str) or not row["goal"].strip():
                raise ValueError(f"{manifest}:{line_number}: goal must be a non-empty string")
            if row.get("action") != "click":
                raise ValueError(f"{manifest}:{line_number}: only click demonstrations are supported")
            for field in ("x", "y", "screen_width", "screen_height"):
                value = row.get(field)
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError(f"{manifest}:{line_number}: {field} must be an integer")
            if row["screen_width"] <= 0 or row["screen_height"] <= 0:
                raise ValueError(f"{manifest}:{line_number}: screen dimensions must be positive")
            with Image.open(screenshot_path) as image:
                if image.size != (row["screen_width"], row["screen_height"]):
                    raise ValueError(f"{manifest}:{line_number}: screenshot dimensions do not match the manifest")
            if not (0 <= row["x"] < row["screen_width"] and 0 <= row["y"] < row["screen_height"]):
                raise ValueError(f"{manifest}:{line_number}: click is outside the recorded screen")
            rows.append(row)
        if not rows:
            raise ValueError(f"No valid demonstrations found in {manifest}")
        self.rows = rows

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        row = self.rows[index]
        with Image.open(self.directory / row["screen"]) as source:
            image = source.convert("RGB").resize((224, 224))
        pixels = torch.from_numpy(__import__("numpy").array(image)).permute(2, 0, 1).float() / 255
        target = torch.tensor([
            row["x"] / row["screen_width"],
            row["y"] / row["screen_height"],
        ], dtype=torch.float32)
        return pixels, torch.tensor(goal_tokens(row["goal"]), dtype=torch.long), target


def split_by_session(dataset: DemoDataset, seed: int) -> tuple[list[int], list[int]]:
    session_indices: dict[str, list[int]] = {}
    for index, row in enumerate(dataset.rows):
        session_indices.setdefault(row["session_id"], []).append(index)
    if len(session_indices) < 2:
        raise ValueError("Record demonstrations in at least two separate sessions for a held-out evaluation")

    sessions = sorted(session_indices)
    random.Random(seed).shuffle(sessions)
    test_count = max(1, round(len(sessions) * 0.2))
    test_sessions = set(sessions[:test_count])
    train_indices = [
        index
        for session_id, indices in session_indices.items()
        if session_id not in test_sessions
        for index in indices
    ]
    test_indices = [
        index
        for session_id, indices in session_indices.items()
        if session_id in test_sessions
        for index in indices
    ]
    return train_indices, test_indices


def evaluate(model: nn.Module, loader: DataLoader) -> float:
    model.eval()
    distances = []
    with torch.no_grad():
        for screen, text, target in loader:
            predicted = model(screen, text)
            distances.extend(torch.linalg.vector_norm(predicted - target, dim=1).tolist())
    return sum(distance <= 0.1 for distance in distances) / max(len(distances), 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data/demos"))
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--checkpoint", type=Path, default=Path("stage1_tiny.pt"))
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("--epochs must be at least 1")
    torch.manual_seed(args.seed)

    dataset = DemoDataset(args.data)
    if len(dataset) < 12:
        raise RuntimeError("Record at least 12 demonstrations before training")
    train_indices, test_indices = split_by_session(dataset, args.seed)
    train_set = torch.utils.data.Subset(dataset, train_indices)
    test_set = torch.utils.data.Subset(dataset, test_indices)
    train_loader = DataLoader(train_set, batch_size=8, shuffle=True)
    test_loader = DataLoader(test_set, batch_size=8)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"training device: {device}")
    model = TinyScreenClickModel().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    loss_function = nn.MSELoss()

    for epoch in range(args.epochs):
        model.train()
        for screen, text, target in train_loader:
            screen, text, target = screen.to(device), text.to(device), target.to(device)
            optimizer.zero_grad()
            loss = loss_function(model(screen, text), target)
            loss.backward()
            optimizer.step()
        print(f"epoch {epoch + 1}/{args.epochs}")

    model_cpu = model.cpu()
    model_score = evaluate(model_cpu, test_loader)
    random_hits = 0
    random_count = 0
    with torch.no_grad():
        for _, _, target in test_loader:
            hits = torch.linalg.vector_norm(torch.rand_like(target) - target, dim=1) <= 0.1
            random_hits += int(hits.sum())
            random_count += len(target)
    random_score = random_hits / max(random_count, 1)
    print(f"held-out session success (normalized distance <= 0.1): {model_score:.3f}")
    print(f"random-click success (same metric): {random_score:.3f}")
    print(f"training demonstrations: {len(train_indices)}; held-out demonstrations: {len(test_indices)}")
    print("Session holdout is not evidence of generalization to new applications or layouts.")
    args.checkpoint.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model_cpu.state_dict(), args.checkpoint)
    print(f"saved checkpoint: {args.checkpoint}")


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import mss
from PIL import Image
from pynput import mouse


def capture_screen(path: Path) -> dict:
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        shot = sct.grab(monitor)
        image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        image.save(path)
        return {"width": monitor["width"], "height": monitor["height"]}


def record(output: Path, goal: str) -> None:
    output.mkdir(parents=True, exist_ok=True)
    log_path = output / "demonstrations.jsonl"
    sequence = 0
    running = True
    session_id = uuid4().hex

    def on_click(x: int, y: int, button: mouse.Button, pressed: bool) -> bool:
        nonlocal sequence
        if not pressed or button != mouse.Button.left:
            return running
        sequence += 1
        timestamp = datetime.now(timezone.utc).isoformat()
        stem = f"{sequence:06d}_{int(time.time() * 1000)}"
        screen_path = output / f"{stem}.png"
        dimensions = capture_screen(screen_path)
        row = {
            "timestamp": timestamp,
            "session_id": session_id,
            "goal": goal,
            "screen": screen_path.name,
            "action": "click",
            "x": int(x),
            "y": int(y),
            "screen_width": dimensions["width"],
            "screen_height": dimensions["height"],
        }
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        print(f"Recorded click {sequence}: ({int(x)}, {int(y)})")
        return running

    print("Recording left clicks. Close this terminal with Ctrl+C to stop.")
    listener = mouse.Listener(on_click=on_click)
    listener.start()
    try:
        listener.join()
    except KeyboardInterrupt:
        listener.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data/demos"))
    parser.add_argument("--goal", default="click the target")
    args = parser.parse_args()
    record(args.output, args.goal)


if __name__ == "__main__":
    main()

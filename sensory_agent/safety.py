from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path


STATE_PATH = Path(os.environ.get("SENSORY_AGENT_STATE", "data/agent_session.json"))
STOP_HOTKEY = "Ctrl+Shift+Escape"


def arm(minutes: int, allowlist: list[str]) -> Path:
    if minutes < 1 or minutes > 240:
        raise ValueError("Session duration must be between 1 and 240 minutes")
    if not allowlist:
        raise ValueError("At least one process allowlist entry is required")

    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    expires = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    state = {
        "armed": True,
        "expires_at": expires.isoformat(),
        "allowlist": allowlist,
        "stop_hotkey": STOP_HOTKEY,
    }
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return STATE_PATH


def read_state() -> dict:
    if not STATE_PATH.exists():
        return {"armed": False}
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"armed": False}
    try:
        expires = datetime.fromisoformat(state["expires_at"])
    except (KeyError, TypeError, ValueError):
        return {"armed": False}
    if datetime.now(timezone.utc) >= expires:
        return {"armed": False}
    state["armed"] = bool(state.get("armed"))
    return state


def validate_action(x: int, y: int, width: int, height: int, active_process: str, state: dict) -> None:
    if not state.get("armed"):
        raise PermissionError("Agent session is not armed")
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError("Action is outside the primary screen")
    allowlist = {name.lower() for name in state.get("allowlist", [])}
    if active_process.lower() not in allowlist:
        raise PermissionError(f"Active process {active_process!r} is not allowlisted")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=int, default=15)
    parser.add_argument("--allowlist", nargs="+", required=True)
    args = parser.parse_args()
    path = arm(args.minutes, args.allowlist)
    print(f"Armed for {args.minutes} minutes. State: {path}")
    print(f"Stop hotkey: {STOP_HOTKEY}")


if __name__ == "__main__":
    main()

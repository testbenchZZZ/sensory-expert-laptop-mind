from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import ZipFile

from PIL import Image


REPO_ID = "ServiceNow/VideoCUA"
SCREEN_WIDTH = 480
SCREEN_HEIGHT = 270


def _safe_component(value: object) -> str:
    component = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value)).strip("._")
    return component or "task"


def _task_entries(archive: ZipFile) -> list[tuple[str, str]]:
    entries = []
    for member in archive.namelist():
        path = PurePosixPath(member)
        if path.name == "action_log.json" and len(path.parts) >= 2:
            entries.append((str(path.parent), member))
    return sorted(entries)


def _extract_task(archive: ZipFile, task_root: str, destination: Path) -> None:
    root = destination.resolve()
    root_parts = PurePosixPath(task_root).parts
    for info in archive.infolist():
        path = PurePosixPath(info.filename)
        if path.parts[:len(root_parts)] != root_parts:
            continue
        if path.is_absolute() or ".." in path.parts or "\\" in info.filename:
            raise ValueError(f"Unsafe path in VideoCUA archive: {info.filename!r}")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError(f"Symbolic links are not allowed in VideoCUA archives: {info.filename!r}")
        target = (destination / Path(*path.parts)).resolve()
        if target != root and root not in target.parents:
            raise ValueError(f"Unsafe path in VideoCUA archive: {info.filename!r}")
        archive.extract(info, destination)


def _numeric(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _read_processed(output: Path) -> tuple[set[tuple[str, str]], set[str]]:
    processed_path = output / "_processed_tasks.jsonl"
    processed: set[tuple[str, str]] = set()
    sessions: set[str] = set()
    if processed_path.exists():
        for line_number, line in enumerate(processed_path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{processed_path}:{line_number}: invalid JSON") from exc
            processed.add((str(record["app_zip"]), str(record["task_id"])))
    manifest = output / "demonstrations.jsonl"
    if manifest.exists():
        for line_number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{manifest}:{line_number}: invalid JSON") from exc
            if isinstance(row, dict) and isinstance(row.get("session_id"), str):
                sessions.add(row["session_id"])
    return processed, sessions


def _save_frame(frame: object, source_width: int, source_height: int, path: Path) -> tuple[float, int, int]:
    image = frame.to_image().convert("RGB")
    scale = min(SCREEN_WIDTH / source_width, SCREEN_HEIGHT / source_height)
    resized_width = max(1, round(source_width * scale))
    resized_height = max(1, round(source_height * scale))
    image = image.resize((resized_width, resized_height), Image.Resampling.LANCZOS)
    offset_x = (SCREEN_WIDTH - resized_width) // 2
    offset_y = (SCREEN_HEIGHT - resized_height) // 2
    canvas = Image.new("RGB", (SCREEN_WIDTH, SCREEN_HEIGHT))
    canvas.paste(image, (offset_x, offset_y))
    canvas.save(path)
    return scale, offset_x, offset_y


def _convert_task(
    task_dir: Path,
    output: Path,
    app_zip: str,
    frame_offset: float,
) -> tuple[list[dict], Counter[str], int]:
    action_path = task_dir / "action_log.json"
    video_path = task_dir / "video" / "video.mp4"
    metadata_path = task_dir / "video" / "video_metadata.json"
    log = json.loads(action_path.read_text(encoding="utf-8"))
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not isinstance(log, dict) or not isinstance(metadata, dict):
        raise ValueError(f"Expected JSON objects for {action_path} and {metadata_path}")
    task_id = log.get("task_id")
    goal = log.get("task_instruction")
    platform = log.get("platform")
    actions = log.get("action_log")
    if task_id is None or not isinstance(goal, str) or not goal.strip():
        raise ValueError(f"Task log is missing task_id or task_instruction: {action_path}")
    if not isinstance(actions, list):
        raise ValueError(f"Task log action_log must be a list: {action_path}")

    import av

    rows: list[dict] = []
    skipped: Counter[str] = Counter()
    click_count = 0
    click_targets = []
    for action_index, action in enumerate(actions):
        if not isinstance(action, dict) or action.get("action_type") != "CLICK":
            continue
        click_count += 1
        timestamp = _numeric(action.get("timestamp"))
        if timestamp is None:
            skipped["invalid_timestamp"] += 1
            continue
        params = action.get("action_params")
        x = _numeric(params.get("x")) if isinstance(params, dict) else None
        y = _numeric(params.get("y")) if isinstance(params, dict) else None
        if x is None or y is None:
            skipped["invalid_coordinates"] += 1
            continue
        click_targets.append((action_index, timestamp, timestamp - frame_offset, x, y))

    if not click_targets:
        return rows, skipped, click_count

    with av.open(str(video_path)) as container:
        if not container.streams.video:
            raise ValueError(f"No video stream in {video_path}")
        stream = container.streams.video[0]
        width, height = stream.cctx.width, stream.cctx.height
        metadata_width = metadata.get("width")
        metadata_height = metadata.get("height")
        if metadata_width is not None and metadata_height is not None:
            if (int(metadata_width), int(metadata_height)) != (width, height):
                raise ValueError(f"Video dimensions disagree with metadata for {video_path}")

        if stream.duration is not None and stream.time_base is not None:
            actual_duration = float(stream.duration * stream.time_base)
        elif container.duration is not None:
            actual_duration = container.duration / av.time_base
        else:
            actual_duration = _numeric(metadata.get("duration_seconds"))
        metadata_duration = _numeric(metadata.get("duration_seconds"))
        if actual_duration is None or actual_duration <= 0:
            raise ValueError(f"Could not determine video duration for {video_path}")
        if metadata_duration is not None:
            fps = _numeric(metadata.get("fps")) or 30.0
            if abs(actual_duration - metadata_duration) > max(0.1, 2 / fps):
                raise ValueError(
                    f"Video duration disagrees with metadata for {video_path}: "
                    f"{actual_duration:.3f}s vs {metadata_duration:.3f}s"
                )
            duration = min(actual_duration, metadata_duration)
        else:
            duration = actual_duration

        valid_targets = []
        for action_index, timestamp, target_time, x, y in click_targets:
            if timestamp < 0 or timestamp >= duration:
                skipped["timestamp_outside_video"] += 1
            elif target_time < 0:
                skipped["frame_offset_before_video"] += 1
            else:
                valid_targets.append((action_index, timestamp, target_time, x, y))

        if not valid_targets:
            return rows, skipped, click_count

        valid_targets.sort(key=lambda item: (item[2], item[0]))
        frames = iter(container.decode(stream))
        next_frame = next(frames, None)
        next_time = (
            float(next_frame.pts * stream.time_base)
            if next_frame is not None and next_frame.pts is not None
            else None
        )
        preceding_frame = None
        for action_index, timestamp, target_time, x, y in valid_targets:
            while next_frame is not None and next_time is not None and next_time <= target_time + 1e-9:
                preceding_frame = next_frame
                next_frame = next(frames, None)
                next_time = (
                    float(next_frame.pts * stream.time_base)
                    if next_frame is not None and next_frame.pts is not None
                    else None
                )
            if preceding_frame is None:
                skipped["no_frame_before_target"] += 1
                continue

            screen_name = (
                f"{_safe_component(app_zip)}_{_safe_component(task_id)}_"
                f"{action_index:04d}.png"
            )
            screen_path = output / screen_name
            scale, offset_x, offset_y = _save_frame(preceding_frame, width, height, screen_path)
            scaled_x = max(0, min(SCREEN_WIDTH - 1, round(x * scale + offset_x)))
            scaled_y = max(0, min(SCREEN_HEIGHT - 1, round(y * scale + offset_y)))
            rows.append(
                {
                    "session_id": f"videocua-{task_id}",
                    "goal": goal,
                    "screen": screen_name,
                    "action": "click",
                    "x": scaled_x,
                    "y": scaled_y,
                    "screen_width": SCREEN_WIDTH,
                    "screen_height": SCREEN_HEIGHT,
                    "source": "VideoCUA",
                    "app": platform,
                    "task_id": task_id,
                    "timestamp": timestamp,
                }
            )
    return rows, skipped, click_count


def convert_archive(zip_path: Path, app_name: str, output: Path, max_tasks: int, frame_offset: float) -> None:
    if max_tasks < 1:
        raise ValueError("--max-tasks must be at least 1")
    if not math.isfinite(frame_offset) or frame_offset < 0:
        raise ValueError("--frame-offset must be a finite non-negative number")
    output.mkdir(parents=True, exist_ok=True)
    processed, existing_sessions = _read_processed(output)
    processed_path = output / "_processed_tasks.jsonl"
    skipped: Counter[str] = Counter()
    task_count = 0
    click_count = 0
    written_count = 0
    extracted_root = output / "_extracted" / _safe_component(app_name)

    with ZipFile(zip_path) as archive:
        for task_root, log_member in _task_entries(archive)[:max_tasks]:
            log = json.loads(archive.read(log_member))
            task_id = log.get("task_id") if isinstance(log, dict) else None
            if task_id is None:
                raise ValueError(f"Missing task_id in {log_member}")
            processed_key = (app_name, str(task_id))
            session_id = f"videocua-{task_id}"
            if processed_key in processed or session_id in existing_sessions:
                continue

            _extract_task(archive, task_root, extracted_root)
            task_dir = extracted_root / Path(*PurePosixPath(task_root).parts)
            rows, task_skipped, task_click_count = _convert_task(
                task_dir, output, app_name, frame_offset
            )
            skipped.update(task_skipped)
            click_count += task_click_count
            if rows:
                manifest = output / "demonstrations.jsonl"
                with manifest.open("a", encoding="utf-8") as handle:
                    for row in rows:
                        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                written_count += len(rows)
                existing_sessions.add(session_id)
            with processed_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"app_zip": app_name, "task_id": str(task_id)}) + "\n")
            processed.add(processed_key)
            task_count += 1

    reason_text = ", ".join(f"{reason}={count}" for reason, count in sorted(skipped.items())) or "none"
    print(
        f"{app_name}: processed {task_count} tasks, wrote {written_count} clicks "
        f"from {click_count} click actions; skipped {sum(skipped.values())} "
        f"actions ({reason_text})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Import VideoCUA click demonstrations.")
    parser.add_argument("--apps", nargs="+", required=True, help="Application zip names without .zip")
    parser.add_argument("--output", type=Path, default=Path("data/videocua"))
    parser.add_argument("--max-tasks", type=int, default=50, help="Maximum tasks per app archive")
    parser.add_argument(
        "--frame-offset",
        type=float,
        default=0.1,
        help="Seconds before each click timestamp to capture (default: 0.1)",
    )
    args = parser.parse_args()
    for app_name in args.apps:
        if app_name in ("", ".", "..") or "/" in app_name or "\\" in app_name:
            parser.error(f"Invalid app name: {app_name!r}")

    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise SystemExit('Install the optional dependencies with: python -m pip install -e ".[video]"') from exc

    output = args.output
    zip_cache = output / "_zips"
    zip_cache.mkdir(parents=True, exist_ok=True)
    for app_name in args.apps:
        zip_path = hf_hub_download(
            repo_id=REPO_ID,
            repo_type="dataset",
            filename=f"raw_data/{app_name}.zip",
            cache_dir=str(zip_cache),
        )
        convert_archive(Path(zip_path), app_name, output, args.max_tasks, args.frame_offset)


if __name__ == "__main__":
    main()

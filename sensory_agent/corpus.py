from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
import subprocess
import sys
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterable


API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "SensoryLaptopMindCorpus/0.1 (local research; provenance-preserving)"


def api(params: dict[str, str]) -> dict:
    params = {**params, "format": "json", "formatversion": "2"}
    url = API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def clean_metadata(value: object) -> str:
    if not isinstance(value, dict):
        return ""
    text = value.get("value", "")
    text = html.unescape(str(text))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_allowed_license(short_name: str, usage_terms: str) -> tuple[bool, str]:
    combined = f"{short_name} {usage_terms}".lower()
    if "noncommercial" in combined or "non-commercial" in combined:
        return False, "noncommercial restriction"
    if "no derivatives" in combined or "no derivative" in combined:
        return False, "derivatives restriction"
    if "cc0" in combined or "public domain" in combined or "creativecommons.org/publicdomain" in combined:
        return True, "allowed"
    if "cc by" in combined or "creative commons attribution" in combined:
        return True, "allowed"
    if "usage terms" in combined and "free" in combined:
        return True, "allowed"
    return False, "license not in default allowlist"


def discover(query: str, media: str, limit: int) -> Iterable[dict]:
    offset = 0
    mime_prefix = "image/" if media == "image" else "video/"
    continuation: str | None = None
    while offset < limit:
        batch = min(50, limit - offset)
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": "6",
            "gsrlimit": str(batch),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
        }
        if continuation:
            params["gsrcontinue"] = continuation
        data = api(params)
        pages = data.get("query", {}).get("pages", [])
        if not pages:
            break
        for page in pages:
            info = (page.get("imageinfo") or [{}])[0]
            if not str(info.get("mime", "")).startswith(mime_prefix):
                continue
            metadata = info.get("extmetadata") or {}
            short_name = clean_metadata(metadata.get("LicenseShortName"))
            usage_terms = clean_metadata(metadata.get("UsageTerms"))
            allowed, reason = is_allowed_license(short_name, usage_terms)
            yield {
                "title": page.get("title", ""),
                "page_url": f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(page.get('title', '').replace(' ', '_'))}",
                "download_url": info.get("url", ""),
                "mime": info.get("mime", ""),
                "width": info.get("width"),
                "height": info.get("height"),
                "license_short_name": short_name,
                "usage_terms": usage_terms,
                "license_url": clean_metadata(metadata.get("LicenseUrl")),
                "credit": clean_metadata(metadata.get("Credit")),
                "artist": clean_metadata(metadata.get("Artist")),
                "allowed_default": allowed,
                "license_decision": reason,
                "source": "Wikimedia Commons",
                "query": query,
            }
        emitted = len(pages)
        offset += emitted
        continuation = data.get("continue", {}).get("gsrcontinue")
        if not continuation:
            break


def safe_filename(title: str) -> str:
    name = title.rsplit(":", 1)[-1]
    invalid = '<>:"/\\|?*'
    name = "".join("_" if char in invalid else char for char in name).strip()
    return name[:180] or "asset"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.digest().hex()


def find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    root = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    matches = list(root.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"))
    return str(matches[0]) if matches else None


def discover_command(args: argparse.Namespace) -> None:
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    allowed_count = 0
    with output.open("w", encoding="utf-8") as handle:
        for record in discover(args.query, args.media, args.limit):
            count += 1
            allowed_count += bool(record["allowed_default"])
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {count} records ({allowed_count} allowed by default) to {output}")


def download_command(args: argparse.Namespace) -> None:
    manifest = args.manifest
    assets = args.assets
    assets.mkdir(parents=True, exist_ok=True)
    records = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line]
    downloaded = 0
    for record in records:
        if not record.get("allowed_default"):
            continue
        url = record.get("download_url")
        if not url:
            continue
        filename = safe_filename(record["title"])
        path = assets / filename
        if path.exists():
            continue
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=120) as response, path.open("wb") as handle:
                shutil.copyfileobj(response, handle)
        except Exception as exc:
            print(f"failed {record['title']}: {exc}", file=sys.stderr)
            continue
        record["asset_path"] = str(path)
        record["sha256"] = sha256(path)
        record["review_status"] = "pending"
        record["downloaded"] = True
        downloaded += 1
    manifest.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records), encoding="utf-8")
    print(f"downloaded {downloaded} assets to {assets}")


def probe_command(args: argparse.Namespace) -> None:
    ffprobe = find_ffmpeg()
    if not ffprobe:
        print("ffmpeg/ffprobe not found", file=sys.stderr)
        return
    ffprobe = str(Path(ffprobe).with_name("ffprobe.exe"))
    for path in args.assets.iterdir():
        if not path.is_file():
            continue
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration,size", "-of", "json", str(path)],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            print(path.name, result.stdout.strip())


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(required=True)

    discover_parser = subparsers.add_parser("discover")
    discover_parser.add_argument("query")
    discover_parser.add_argument("--media", choices=("image", "video"), default="image")
    discover_parser.add_argument("--limit", type=int, default=100)
    discover_parser.add_argument("--output", type=Path, default=Path("data/corpus/manifest.jsonl"))
    discover_parser.set_defaults(func=discover_command)

    download_parser = subparsers.add_parser("download")
    download_parser.add_argument("--manifest", type=Path, default=Path("data/corpus/manifest.jsonl"))
    download_parser.add_argument("--assets", type=Path, default=Path("data/corpus/assets"))
    download_parser.set_defaults(func=download_command)

    probe_parser = subparsers.add_parser("probe")
    probe_parser.add_argument("--assets", type=Path, default=Path("data/corpus/assets"))
    probe_parser.set_defaults(func=probe_command)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

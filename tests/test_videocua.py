import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from sensory_agent.videocua import convert_archive


HAS_AV = importlib.util.find_spec("av") is not None


@unittest.skipUnless(HAS_AV, "install the optional video dependencies to run VideoCUA tests")
class VideoCUAImportTests(unittest.TestCase):
    def make_archive(self, directory: Path) -> Path:
        import av

        task_id = 42
        task_dir = directory / "task"
        video_dir = task_dir / "video"
        video_dir.mkdir(parents=True)
        video_path = video_dir / "video.mp4"
        container = av.open(str(video_path), mode="w")
        stream = container.add_stream("mpeg4", rate=10)
        stream.cctx.width = 64
        stream.cctx.height = 36
        stream.cctx.pix_fmt = "yuv420p"
        for frame_index in range(10):
            if frame_index < 6:
                color = (0, 0, 0)
            elif frame_index < 8:
                color = (0, 255, 0)
            else:
                color = (255, 255, 255)
            image = Image.new("RGB", (64, 36), color)
            frame = av.VideoFrame.from_image(image)
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
        container.close()

        action_log = {
            "task_id": task_id,
            "task_instruction": "Click the target",
            "platform": "Conky",
            "action_log": [
                {
                    "action_type": "CLICK",
                    "timestamp": 0.8,
                    "action_params": {"x": 16, "y": 8, "numClicks": 1},
                },
                {
                    "action_type": "CLICK",
                    "timestamp": 1.2,
                    "action_params": {"x": 32, "y": 16, "numClicks": 1},
                },
            ],
        }
        metadata = {
            "total_frames": 10,
            "fps": 10.0,
            "duration_seconds": 1.0,
            "width": 64,
            "height": 36,
        }
        (task_dir / "action_log.json").write_text(json.dumps(action_log), encoding="utf-8")
        (video_dir / "video_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        archive_path = directory / "Conky.zip"
        with ZipFile(archive_path, "w") as archive:
            for path in task_dir.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(directory).as_posix())
        return archive_path

    def test_converts_clicks_to_pre_click_frames_and_skips_out_of_video_action(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = self.make_archive(root)
            output = root / "out"

            convert_archive(archive, "Conky", output, max_tasks=50, frame_offset=0.2)

            rows = [
                json.loads(line)
                for line in (output / "demonstrations.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(
                row,
                {
                    "session_id": "videocua-42",
                    "goal": "Click the target",
                    "screen": "Conky_42_0000.png",
                    "action": "click",
                    "x": 120,
                    "y": 60,
                    "screen_width": 480,
                    "screen_height": 270,
                    "source": "VideoCUA",
                    "app": "Conky",
                    "task_id": 42,
                    "timestamp": 0.8,
                },
            )
            with Image.open(output / row["screen"]) as frame:
                self.assertEqual(frame.size, (480, 270))
                red, green, blue = frame.getpixel((240, 135))
                self.assertLess(red, 80)
                self.assertGreater(green, 120)
                self.assertLess(blue, 80)

            processed = (output / "_processed_tasks.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(processed), 1)
            convert_archive(archive, "Conky", output, max_tasks=50, frame_offset=0.2)
            rows_again = (output / "demonstrations.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(rows_again), 1)


if __name__ == "__main__":
    unittest.main()

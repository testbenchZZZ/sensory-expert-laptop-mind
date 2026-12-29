import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from sensory_agent.train_stage1 import DemoDataset, split_by_session


class DemoDatasetTests(unittest.TestCase):
    def create_dataset(self, directory: Path, rows: list[dict]) -> DemoDataset:
        for index, row in enumerate(rows):
            Image.new("RGB", (16, 16), color=(index, 0, 0)).save(directory / row["screen"])
        manifest = directory / "demonstrations.jsonl"
        manifest.write_text(
            "".join(json.dumps(row) + "\n" for row in rows),
            encoding="utf-8",
        )
        return DemoDataset(directory)

    def row(self, index: int, session_id: str = "session-a") -> dict:
        return {
            "session_id": session_id,
            "goal": "click target",
            "screen": f"screen-{index}.png",
            "action": "click",
            "x": 5,
            "y": 7,
            "screen_width": 16,
            "screen_height": 16,
        }

    def test_split_keeps_each_session_wholly_in_one_partition(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            rows = []
            for index, session_id in enumerate(("session-a", "session-a", "session-b", "session-c")):
                rows.append(self.row(index, session_id))
            dataset = self.create_dataset(directory, rows)

            train, test = split_by_session(dataset, seed=7)
            train_sessions = {dataset.rows[index]["session_id"] for index in train}
            test_sessions = {dataset.rows[index]["session_id"] for index in test}

            self.assertTrue(train)
            self.assertTrue(test)
            self.assertFalse(train_sessions & test_sessions)
            self.assertEqual((train, test), split_by_session(dataset, seed=7))

    def test_requires_multiple_sessions_for_evaluation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            dataset = self.create_dataset(directory, [self.row(0), self.row(1)])

            with self.assertRaisesRegex(ValueError, "at least two separate sessions"):
                split_by_session(dataset, seed=7)

    def test_rejects_click_outside_recorded_screen(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            row = self.row(0)
            row["x"] = 16
            Image.new("RGB", (16, 16)).save(directory / row["screen"])
            (directory / "demonstrations.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "outside the recorded screen"):
                DemoDataset(directory)

    def test_rejects_screenshot_dimensions_that_disagree_with_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            row = self.row(0)
            row["screen_width"] = 20
            Image.new("RGB", (16, 16)).save(directory / row["screen"])
            (directory / "demonstrations.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "dimensions do not match"):
                DemoDataset(directory)

    def test_requires_session_id(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            row = self.row(0)
            del row["session_id"]
            Image.new("RGB", (16, 16)).save(directory / row["screen"])
            (directory / "demonstrations.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "session_id is required"):
                DemoDataset(directory)

    def test_accepts_videocua_metadata_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            row = self.row(0)
            row.update(
                {
                    "source": "VideoCUA",
                    "app": "Conky",
                    "task_id": 42,
                    "timestamp": 5.748,
                }
            )
            dataset = self.create_dataset(directory, [row])

            self.assertEqual(len(dataset), 1)
            self.assertEqual(dataset.rows[0]["source"], "VideoCUA")
            self.assertEqual(dataset.rows[0]["app"], "Conky")
            self.assertEqual(dataset.rows[0]["task_id"], 42)
            self.assertEqual(dataset.rows[0]["timestamp"], 5.748)


if __name__ == "__main__":
    unittest.main()

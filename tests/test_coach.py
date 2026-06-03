"""Unit tests for coach.split_log_and_message and coach._jsonl_delta.

Run from repo root:  python -m unittest tests.test_coach
"""

from __future__ import annotations

import datetime as _dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pomodan import coach


class SplitLogAndMessage(unittest.TestCase):
    def test_canonical_two_part_response(self):
        raw = (
            "LOG: - **10:30** — Worked on booking-flow tests, added 3 cases [Q2]\n"
            "---\n"
            "Quick break! Stretch your shoulders and look out the window.\n"
        )
        log, body = coach.split_log_and_message(raw)
        self.assertEqual(log, "- **10:30** — Worked on booking-flow tests, added 3 cases [Q2]")
        self.assertEqual(body, "Quick break! Stretch your shoulders and look out the window.")

    def test_extra_blank_lines_around_separator(self):
        raw = (
            "LOG: - **11:00** — Same focus as 10:30.\n"
            "\n"
            "---\n"
            "\n"
            "Quick break! Roll your shoulders.\n"
        )
        log, body = coach.split_log_and_message(raw)
        self.assertEqual(log, "- **11:00** — Same focus as 10:30.")
        self.assertEqual(body, "Quick break! Roll your shoulders.")

    def test_no_log_prefix_returns_full_body(self):
        raw = "Quick break! Just stretch.\n"
        log, body = coach.split_log_and_message(raw)
        self.assertIsNone(log)
        self.assertEqual(body, "Quick break! Just stretch.")

    def test_empty_input(self):
        log, body = coach.split_log_and_message("")
        self.assertIsNone(log)
        self.assertEqual(body, "")

    def test_log_prefix_case_insensitive_and_padded(self):
        raw = "  log :   - **09:00** — start of day\n---\nGo.\n"
        log, body = coach.split_log_and_message(raw)
        self.assertEqual(log, "- **09:00** — start of day")
        self.assertEqual(body, "Go.")

    def test_multiline_body_preserved(self):
        raw = (
            "LOG: - **12:00** — finished controller refactor [Q2]\n"
            "---\n"
            "Quick break! Drink water.\n"
            "Then look out the window for 30s.\n"
        )
        log, body = coach.split_log_and_message(raw)
        self.assertEqual(log, "- **12:00** — finished controller refactor [Q2]")
        self.assertIn("Drink water", body)
        self.assertIn("Then look out the window", body)


class JsonlDelta(unittest.TestCase):
    def _write_jsonl(self, folder: Path, name: str, events: list[dict]) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        with open(path, "w", encoding="utf-8") as f:
            for e in events:
                f.write(json.dumps(e) + "\n")
        return path

    def test_returns_sentinel_when_dir_missing(self):
        result = coach._jsonl_delta(Path("/no/such/dir/here"), "10:00")
        self.assertIn("not found", result)

    def test_filters_events_before_cutoff(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = root / "C--code-test"
            today = _dt.date.today().isoformat()

            def utc_iso_for_local(hh: int, mm: int) -> str:
                local = _dt.datetime.combine(
                    _dt.date.today(), _dt.time(hh, mm)
                )
                return local.astimezone(_dt.timezone.utc).isoformat().replace("+00:00", "Z")

            events = [
                {
                    "timestamp": utc_iso_for_local(9, 0),
                    "message": {"role": "user", "content": "before cutoff"},
                },
                {
                    "timestamp": utc_iso_for_local(10, 30),
                    "message": {"role": "assistant", "content": "after cutoff"},
                },
            ]
            self._write_jsonl(project, "session.jsonl", events)

            result = coach._jsonl_delta(root, "10:00")
            self.assertIn("after cutoff", result)
            self.assertNotIn("before cutoff", result)

    def test_no_matching_events_returns_friendly_sentinel(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = root / "C--code-test"
            old = (
                _dt.datetime.combine(_dt.date.today(), _dt.time(8, 0))
                .astimezone(_dt.timezone.utc)
                .isoformat()
                .replace("+00:00", "Z")
            )
            events = [{"timestamp": old, "message": {"role": "user", "content": "nope"}}]
            self._write_jsonl(project, "s.jsonl", events)
            result = coach._jsonl_delta(root, "10:00")
            self.assertIn("no new activity", result)


if __name__ == "__main__":
    unittest.main()

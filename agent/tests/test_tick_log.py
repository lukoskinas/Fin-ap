import json
import os
import tempfile

from agent.tick_log import write_tick_entry


class TestWriteTickEntry:
    def test_appends_jsonl_entry(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
            path = f.name

        try:
            entry = {
                "timestamp": "2026-04-14T15:30:00Z",
                "reasoning": "Test reasoning",
                "proposals": [{"side": "BUY", "symbol": "AAPL", "amount": 500}],
                "executed": [],
                "rejected": [],
                "failed": [],
                "portfolio_snapshot": {"cash": 10000, "total_value": 15000, "total_pnl_percent": 5.0},
            }
            write_tick_entry(path, entry)

            with open(path) as f:
                lines = f.readlines()
            assert len(lines) == 1
            parsed = json.loads(lines[0])
            assert parsed["reasoning"] == "Test reasoning"
            assert parsed["proposals"][0]["symbol"] == "AAPL"
        finally:
            os.unlink(path)

    def test_appends_multiple_entries(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False) as f:
            path = f.name

        try:
            entry1 = {"timestamp": "2026-04-14T15:30:00Z", "reasoning": "First"}
            entry2 = {"timestamp": "2026-04-14T15:45:00Z", "reasoning": "Second"}
            write_tick_entry(path, entry1)
            write_tick_entry(path, entry2)

            with open(path) as f:
                lines = f.readlines()
            assert len(lines) == 2
            assert json.loads(lines[0])["reasoning"] == "First"
            assert json.loads(lines[1])["reasoning"] == "Second"
        finally:
            os.unlink(path)

    def test_creates_file_if_missing(self):
        path = tempfile.mktemp(suffix=".log")
        try:
            write_tick_entry(path, {"timestamp": "2026-04-14T15:30:00Z"})
            assert os.path.exists(path)
            with open(path) as f:
                assert len(f.readlines()) == 1
        finally:
            if os.path.exists(path):
                os.unlink(path)

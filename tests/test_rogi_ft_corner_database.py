import csv
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from corner_database import merge_history, load_history


class CornerDatabaseTests(unittest.TestCase):
    def test_valid_rows_are_saved_and_duplicates_are_not_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "historia.csv"
            rows = [
                {"date": "2026-12-01", "league": "Liga A", "home": "FC Alpha",
                 "away": "Beta", "home_corners": "6", "away_corners": "4"},
                {"date": "2026-12-01", "league": "Liga A", "home": "Alpha",
                 "away": "Beta", "home_corners": "6", "away_corners": "4"},
                {"date": "2026-12-03", "home": "Future", "away": "Team",
                 "home_corners": 5, "away_corners": 5},
                {"date": "2026-12-01", "home": "Bad", "away": "Row",
                 "home_corners": -1, "away_corners": 3},
                {"date": "2026-12-01", "home": "NoData", "away": "Team",
                 "home_corners": "", "away_corners": 3},
            ]
            result = merge_history(rows, path=path, today="2026-12-02")
            self.assertEqual(result["added"], 1)
            self.assertEqual(result["rejected"], 3)
            saved = load_history(path)
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["total_corners"], 10)

    def test_cornerflick_can_replace_open_matchday_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "historia.csv"
            merge_history([{
                "date": "2026-12-01", "home": "Alpha", "away": "Beta",
                "home_corners": 5, "away_corners": 4,
                "source": "Open Matchday",
            }], path=path)
            result = merge_history([{
                "date": "2026-12-01", "home": "Alpha", "away": "Beta",
                "home_corners": 6, "away_corners": 4,
                "source": "Cornerflick",
            }], path=path)
            saved = load_history(path)
            self.assertEqual(result["total"], 1)
            self.assertEqual(saved[0]["home_corners"], 6)
            self.assertEqual(saved[0]["source"], "Cornerflick")

    def test_csv_has_stable_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "historia.csv"
            merge_history([], path=path)
            with path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(next(csv.reader(handle)), [
                    "date", "league", "home", "away", "home_corners",
                    "away_corners", "total_corners", "source",
                ])


if __name__ == "__main__":
    unittest.main()

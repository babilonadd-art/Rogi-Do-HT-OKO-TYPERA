"""Small, durable local store for confirmed full-time corner results.

Schema v1: one row per completed fixture with confirmed home/away corner counts.

The collector imports only rows that contain both sides' final corner counts.
No predictions or inferred totals are ever written to this file.
"""
from __future__ import annotations

import csv
import os
import re
import tempfile
import unicodedata
from datetime import date, datetime
from pathlib import Path

FIELDS = (
    "date", "league", "home", "away", "home_corners", "away_corners",
    "total_corners", "source",
)
DEFAULT_PATH = Path(os.getenv("CORNER_HISTORY_CSV", "data/historia.csv"))


def _team_key(value: object) -> str:
    raw = str(value or "").replace("ł", "l").replace("Ł", "L")
    raw = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode().lower()
    tokens = re.findall(r"[a-z0-9]+", raw)
    tokens = [token for token in tokens if token not in {"fc", "cf", "sc", "afc", "club", "the"}]
    return "".join(tokens)


def _date_key(value: object) -> str:
    raw = str(value or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def _corner_count(value: object) -> int | None:
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    if number < 0 or not number.is_integer():
        return None
    return int(number)


def normalize_row(row: dict, today: str | None = None) -> dict | None:
    """Return a validated FT-corner record or None for incomplete/invalid data."""
    if not isinstance(row, dict):
        return None
    match_date = _date_key(row.get("date") or row.get("kickoff_at"))
    home = str(row.get("home") or row.get("home_team") or "").strip()
    away = str(row.get("away") or row.get("away_team") or "").strip()
    home_corners = _corner_count(row.get("home_corners"))
    away_corners = _corner_count(row.get("away_corners"))
    if not match_date or not home or not away or _team_key(home) == _team_key(away):
        return None
    if home_corners is None or away_corners is None:
        return None
    if today and match_date > today:
        return None
    return {
        "date": match_date,
        "league": str(row.get("league") or row.get("competition") or "").strip(),
        "home": home,
        "away": away,
        "home_corners": home_corners,
        "away_corners": away_corners,
        "total_corners": home_corners + away_corners,
        "source": str(row.get("source") or "Open Matchday").strip(),
    }


def _identity(row: dict) -> tuple:
    teams = sorted((_team_key(row["home"]), _team_key(row["away"])))
    return row["date"], teams[0], teams[1]


def _source_rank(source: str) -> int:
    name = str(source or "").lower()
    if "cornerflick" in name:
        return 2
    if "open matchday" in name:
        return 1
    return 0


def load_history(path: str | Path = DEFAULT_PATH) -> list[dict]:
    file_path = Path(path)
    if not file_path.exists():
        return []
    with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [row for raw in csv.DictReader(handle)
                if (row := normalize_row(raw)) is not None]


def merge_history(
    incoming_rows: list[dict],
    path: str | Path = DEFAULT_PATH,
    today: str | None = None,
) -> dict:
    """Merge fresh source rows, deduplicate fixtures, and atomically persist CSV."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    current = load_history(file_path)
    merged = {_identity(row): row for row in current}
    added = updated = rejected = 0

    for raw in incoming_rows or []:
        row = normalize_row(raw, today=today)
        if row is None:
            rejected += 1
            continue
        key = _identity(row)
        previous = merged.get(key)
        if previous is None:
            merged[key] = row
            added += 1
            continue
        # Prefer Cornerflick's match-level statistic over the bulk CSV.
        # For the same source, accept refreshed values from the latest run.
        if (_source_rank(row["source"]) >= _source_rank(previous["source"])
                and row != previous):
            merged[key] = row
            updated += 1

    rows = sorted(merged.values(), key=lambda item: (item["date"], item["league"], item["home"], item["away"]))
    fd, temp_name = tempfile.mkstemp(prefix="corner-history-", suffix=".csv", dir=str(file_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temp_name, file_path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)

    return {
        "added": added,
        "updated": updated,
        "rejected": rejected,
        "total": len(rows),
        "path": str(file_path),
    }

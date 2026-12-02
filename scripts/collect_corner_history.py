#!/usr/bin/env python3
"""Build the CSV from Cornerflick match JSON already cached by the bot.

This job makes no HTTP requests. The five-minute ROGI FT scan populates the
Cornerflick cache; this scheduled job materializes those confirmed records.
"""
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cornerflick_source
from corner_database import merge_history

CACHE_DB = Path(cornerflick_source.CACHE_DB)
TZ = ZoneInfo("Europe/Warsaw")


def main():
    if not CACHE_DB.exists():
        print(f"Brak cache Cornerflick ({CACHE_DB}); baza CSV pozostaje bez zmian.")
        return
    conn = sqlite3.connect(str(CACHE_DB), timeout=30)
    try:
        rows = conn.execute(
            "SELECT cache_key,payload FROM cornerflick_cache "
            "WHERE cache_key LIKE 'cornerflick:match:%'"
        ).fetchall()
        seasons = conn.execute(
            "SELECT cache_key,payload FROM cornerflick_cache "
            "WHERE cache_key LIKE 'cornerflick:season:%'"
        ).fetchall()
    except sqlite3.Error as exc:
        raise SystemExit(f"Nie można odczytać cache Cornerflick: {exc}")
    finally:
        conn.close()

    today = datetime.now(TZ).date().isoformat()
    # Recover the competition slug from the season index cache. Match-detail
    # payloads are keyed by match ID, while season indexes retain the league.
    match_leagues = {}
    for cache_key, raw_payload in seasons:
        league_slug = str(cache_key).split("cornerflick:season:", 1)[-1]
        try:
            season_payload = json.loads(raw_payload)
        except (TypeError, ValueError):
            continue
        for item in (season_payload or {}).get("matches") or []:
            for identity in (item.get("id"), item.get("dataset_url"), item.get("url")):
                if identity:
                    match_leagues[str(identity)] = league_slug

    confirmed = []
    for cache_key, raw_payload in rows:
        try:
            payload = json.loads(raw_payload)
        except (TypeError, ValueError):
            continue
        row = cornerflick_source._extract_corner_row(payload)
        if row:
            cache_id = str(cache_key).split("cornerflick:match:", 1)[-1]
            row["league"] = match_leagues.get(cache_id, "")
            row["source"] = "Cornerflick"
            confirmed.append(row)

    result = merge_history(confirmed, today=today)
    print(
        "ROGI FT lokalna historia:",
        f"cache={len(rows)}",
        f"league_indexes={len(seasons)}",
        f"with_league={sum(1 for row in confirmed if row.get('league'))}",
        f"potwierdzone={len(confirmed)}",
        f"dodano={result['added']}",
        f"zaktualizowano={result['updated']}",
        f"odrzucono={result['rejected']}",
        f"łącznie={result['total']}",
    )


if __name__ == "__main__":
    main()

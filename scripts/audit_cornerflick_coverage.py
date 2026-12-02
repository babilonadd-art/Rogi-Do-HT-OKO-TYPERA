#!/usr/bin/env python3
"""Pełny audyt Cornerflick: wszystkie zakończone mecze z indeksów lig.

Każdy zakończony mecz z każdego dostępnego indeksu sezonu jest sprawdzany
w danych szczegółowych pod kątem rzeczywistych statystyk rożnych FT.
Wyniki są buforowane w SQLite i raportowane do data/cornerflick_coverage.json.
Skrypt nie publikuje typów i nie modyfikuje bazy typów.
Dane Cornerflick: CC BY 4.0 — https://cornerflick.com/data
"""
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cornerflick_source as cf

OUT = ROOT / "data" / "cornerflick_coverage.json"
INDEX_WORKERS = 4
MATCH_WORKERS = 4
FINISHED = {"finished", "ft", "complete", "completed"}


def _finished_matches(payload):
    matches = (payload or {}).get("matches") or []
    rows = [
        item for item in matches
        if str(item.get("status") or "").strip().lower() in FINISHED
    ]
    rows.sort(key=lambda item: str(item.get("kickoff_at") or ""), reverse=True)
    return rows


def _identity(item):
    return str(item.get("id") or item.get("dataset_url") or item.get("url") or "")


def _check_match(item):
    payload = cf._match_payload(item)
    if not payload:
        return {"ok": False, "reason": "brak_danych_meczu"}
    row = cf._extract_corner_row(payload)
    if not row:
        return {"ok": False, "reason": "brak_statystyk_rożnych_FT"}
    return {
        "ok": True,
        "date": row["date"],
        "home": row["home"],
        "away": row["away"],
        "home_corners": row["home_corners"],
        "away_corners": row["away_corners"],
        "url": row.get("cornerflick_url"),
    }


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    entries = cf._load_league_index()
    if not entries:
        raise SystemExit("Nie udało się pobrać indeksu lig Cornerflick — audyt przerwany.")

    seasons = {}
    with ThreadPoolExecutor(max_workers=INDEX_WORKERS) as pool:
        futures = {pool.submit(cf._season_data, item["slug"]): item for item in entries}
        for future in as_completed(futures):
            item = futures[future]
            try:
                payload = future.result()
            except Exception as exc:
                payload = None
                logging.warning("Indeks %s: %s", item["slug"], exc)
            seasons[item["slug"]] = payload

    league_rows = []
    unique_matches = {}
    for item in entries:
        slug = item["slug"]
        payload = seasons.get(slug)
        finished = _finished_matches(payload) if isinstance(payload, dict) else []
        league_rows.append({
            "slug": slug,
            "name": item["name"],
            "index_ok": isinstance(payload, dict),
            "matches_in_index": len((payload or {}).get("matches") or []) if isinstance(payload, dict) else 0,
            "finished_matches_in_index": len(finished),
            "checked_matches": 0,
            "matches_with_corners": 0,
            "missing_corner_stats": 0,
            "match_data_errors": 0,
            "corner_stats_found": False,
        })
        for match in finished:
            identity = _identity(match)
            if identity:
                unique_matches.setdefault(identity, match)

    logging.info(
        "Cornerflick: do sprawdzenia %s unikalnych zakończonych meczów z %s lig",
        len(unique_matches), len(entries)
    )
    checked = {}
    with ThreadPoolExecutor(max_workers=MATCH_WORKERS) as pool:
        futures = {pool.submit(_check_match, match): identity
                   for identity, match in unique_matches.items()}
        for future in as_completed(futures):
            identity = futures[future]
            try:
                checked[identity] = future.result()
            except Exception as exc:
                checked[identity] = {"ok": False, "reason": "wyjątek: " + str(exc)[:180]}

    for league in league_rows:
        payload = seasons.get(league["slug"])
        finished = _finished_matches(payload) if isinstance(payload, dict) else []
        results = [checked.get(_identity(match), {"ok": False, "reason": "brak_wyniku_audytu"})
                   for match in finished if _identity(match)]
        league["checked_matches"] = len(results)
        league["matches_with_corners"] = sum(1 for result in results if result.get("ok"))
        league["missing_corner_stats"] = sum(
            1 for result in results if result.get("reason") == "brak_statystyk_rożnych_FT"
        )
        league["match_data_errors"] = len(results) - league["matches_with_corners"] - league["missing_corner_stats"]
        league["corner_stats_found"] = league["matches_with_corners"] > 0
        league["corner_stats_rate_percent"] = round(
            100 * league["matches_with_corners"] / len(results), 1
        ) if results else None

    indexes_loaded = sum(1 for row in league_rows if row["index_ok"])
    leagues_with_finished = sum(1 for row in league_rows if row["finished_matches_in_index"] > 0)
    leagues_with_corners = sum(1 for row in league_rows if row["corner_stats_found"])
    total_checked = sum(row["checked_matches"] for row in league_rows)
    total_with_corners = sum(row["matches_with_corners"] for row in league_rows)
    total_missing = sum(row["missing_corner_stats"] for row in league_rows)
    total_errors = sum(row["match_data_errors"] for row in league_rows)

    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source": "Cornerflick",
        "source_license": "CC BY 4.0",
        "method": "Pełny audyt wszystkich zakończonych meczów z każdego pobranego indeksu sezonu; weryfikacja szczegółowego JSON i wartości corners home/away. Cache SQLite ogranicza ponowne pobieranie.",
        "summary": {
            "competitions_in_catalog": len(entries),
            "season_indexes_loaded": indexes_loaded,
            "leagues_with_finished_matches": leagues_with_finished,
            "leagues_with_corner_stats": leagues_with_corners,
            "finished_matches_in_indexes": sum(row["finished_matches_in_index"] for row in league_rows),
            "unique_finished_matches_checked": total_checked,
            "matches_with_corner_stats": total_with_corners,
            "matches_without_corner_stats": total_missing,
            "match_data_errors": total_errors,
            "corner_stats_coverage_percent": round(100 * total_with_corners / total_checked, 1) if total_checked else 0,
        },
        "leagues": league_rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("CORNERFLICK FULL HISTORY AUDIT")
    for key, value in report["summary"].items():
        print(f"{key}={value}")
    for league in league_rows:
        print(
            f'{league["slug"]}: checked={league["checked_matches"]} '
            f'corners={league["matches_with_corners"]} '
            f'missing={league["missing_corner_stats"]} '
            f'errors={league["match_data_errors"]}'
        )
    print(f"Raport: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

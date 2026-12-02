#!/usr/bin/env python3
"""Audyt pokrycia Cornerflick: wszystkie indeksy lig + próbka meczów FT.

Pobiera każdy indeks sezonu z katalogu Cornerflick, a następnie sprawdza
do 3 najnowszych zakończonych meczów na ligę pod kątem rzeczywistych statystyk
rożnych. Wynik zapisuje do data/cornerflick_coverage.json.
Nie publikuje typów i nie modyfikuje bazy typów.
Dane Cornerflick: CC BY 4.0 — https://cornerflick.com/data
"""
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import cornerflick_source as cf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "cornerflick_coverage.json"
SAMPLE_PER_LEAGUE = 3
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
    jobs = []
    for item in entries:
        slug = item["slug"]
        payload = seasons.get(slug)
        finished = _finished_matches(payload) if isinstance(payload, dict) else []
        sampled = finished[:SAMPLE_PER_LEAGUE]
        league_rows.append({
            "slug": slug,
            "name": item["name"],
            "index_ok": isinstance(payload, dict),
            "matches_in_index": len((payload or {}).get("matches") or []) if isinstance(payload, dict) else 0,
            "finished_matches_in_index": len(finished),
            "sample_size": len(sampled),
            "sample_results": [],
        })
        for match in sampled:
            jobs.append((slug, match))

    checked = {}
    with ThreadPoolExecutor(max_workers=MATCH_WORKERS) as pool:
        futures = {pool.submit(_check_match, match): (slug, match) for slug, match in jobs}
        for future in as_completed(futures):
            slug, match = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {"ok": False, "reason": "wyjątek: " + str(exc)[:180]}
            checked.setdefault(slug, []).append(result)

    for row in league_rows:
        results = checked.get(row["slug"], [])
        row["sample_results"] = sorted(results, key=lambda x: x.get("date", ""), reverse=True)
        row["sample_with_corners"] = sum(1 for result in results if result.get("ok"))
        row["corner_stats_found"] = row["sample_with_corners"] > 0
        row["sample_errors"] = sum(1 for result in results if not result.get("ok"))

    index_ok = sum(1 for row in league_rows if row["index_ok"])
    leagues_sampled = sum(1 for row in league_rows if row["sample_size"] > 0)
    leagues_with_corners = sum(1 for row in league_rows if row["corner_stats_found"])
    matches_checked = sum(len(row["sample_results"]) for row in league_rows)
    matches_with_corners = sum(row["sample_with_corners"] for row in league_rows)

    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source": "Cornerflick",
        "source_license": "CC BY 4.0",
        "method": "Wszystkie indeksy sezonów; do 3 najnowszych zakończonych meczów na ligę; kontrola danych JSON meczu i statystyki corners home/away.",
        "sample_per_league": SAMPLE_PER_LEAGUE,
        "summary": {
            "competitions_in_catalog": len(entries),
            "season_indexes_loaded": index_ok,
            "leagues_with_finished_matches": leagues_sampled,
            "leagues_with_corner_stats_in_sample": leagues_with_corners,
            "sampled_matches": matches_checked,
            "sampled_matches_with_corner_stats": matches_with_corners,
            "corner_stats_sample_rate_percent": round(100 * matches_with_corners / matches_checked, 1) if matches_checked else 0,
        },
        "leagues": league_rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("CORNERFLICK COVERAGE AUDIT")
    for key, value in report["summary"].items():
        print(f"{key}={value}")
    print(f"Raport: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

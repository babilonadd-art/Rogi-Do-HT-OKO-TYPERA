#!/usr/bin/env python3
"""Nightly collector: append confirmed FT corner results to the repo-local CSV."""
from datetime import datetime
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

# A script launched from scripts/ has that folder as sys.path[0]; add repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import Main
from corner_database import merge_history

TZ = ZoneInfo("Europe/Warsaw")


def main():
    today = datetime.now(TZ).date().isoformat()
    print("ROGI FT history collector —", today)
    rows = Main.load_all_matchday_results()
    if not rows:
        raise SystemExit("Źródło nie zwróciło żadnych rekordów; baza nie została nadpisana.")
    result = merge_history(rows, today=today)
    print(
        "Historia FT:",
        f"pobrano={len(rows)}",
        f"dodano={result['added']}",
        f"zaktualizowano={result['updated']}",
        f"odrzucono={result['rejected']}",
        f"łącznie={result['total']}",
        f"plik={result['path']}",
    )
    if result["total"] == 0:
        raise SystemExit("Brak potwierdzonych wyników z liczbą rożnych; sprawdź źródło.")


if __name__ == "__main__":
    main()

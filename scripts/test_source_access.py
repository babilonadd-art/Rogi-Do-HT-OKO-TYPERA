#!/usr/bin/env python3
"""Second-stage public-page diagnostics for Flashscore mobile and NowGoal."""
import re
from curl_cffi import requests

UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)
BASE_HEADERS = {
    "User-Agent": UA,
    "Accept-Language": "en-US,en;q=0.9",
}
CORNER_TERMS = ("corner kicks", "corner", "角球", "rohov", "rożn")


def get(url, headers=None):
    merged = dict(BASE_HEADERS)
    if headers:
        merged.update(headers)
    return requests.get(
        url, headers=merged, impersonate="chrome", timeout=20,
        allow_redirects=True,
    )


def report(label, response):
    body = response.text
    hits = [term for term in CORNER_TERMS if term in body.lower()]
    print(
        f"{label}: HTTP {response.status_code}; final={response.url}; "
        f"bytes={len(response.content)}; corner_terms={hits or 'NONE'}"
    )
    return body


def check_flashscore():
    print("\n=== FLASHSCORE MOBILE ===")
    try:
        html = report("homepage", get("https://www.flashscore.mobi/"))
        # Restrict extraction to Flashscore event-row IDs; do not treat arbitrary
        # eight-character words in scripts/assets as match identifiers.
        ids = list(dict.fromkeys(re.findall(
            r'''(?:id=["']g_1_|mid=)([A-Za-z0-9]{8})''', html
        )))
        print(f"Football match IDs found in page markup: {ids[:8] or 'NONE'}")
        feed_headers = {
            "Referer": "https://www.flashscore.mobi/",
            "Origin": "https://www.flashscore.mobi",
            "x-fsign": "SW9D1eZo",
            "Accept": "*/*",
        }
        for match_id in ids[:3]:
            url = f"https://2.flashscore.ninja/2/x/feed/df_st_1_{match_id}"
            try:
                r = get(url, feed_headers)
                body = r.text
                hits = [term for term in CORNER_TERMS if term in body.lower()]
                print(
                    f"stats_feed {match_id}: HTTP {r.status_code}; "
                    f"bytes={len(r.content)}; corner_terms={hits or 'NONE'}; "
                    f"has_corner_value={bool(re.search(r'Corner kicks.{0,80}[0-9]', body, re.I))}"
                )
            except Exception as exc:
                print(f"stats_feed {match_id}: ERROR {type(exc).__name__}: {exc}")
    except Exception as exc:
        print(f"Flashscore ERROR: {type(exc).__name__}: {exc}")


def check_nowgoal():
    print("\n=== NOWGOAL ===")
    # This is a real public match detail URL; the page includes final corner
    # events and the full-time/half-time corner statistics table.
    url = "https://www.nowgoal.net/match/live-3105655"
    try:
        r = get(url)
        body = report("verified_match_detail", r)
        fragments = [
            re.sub(r"\s+", " ", line).strip()[:220]
            for line in body.splitlines()
            if any(term in line.lower() for term in CORNER_TERMS)
        ]
        print(f"corner-related source fragments: {fragments[:10] or 'NONE'}")
        print(
            "corner event markers:",
            len(re.findall(r"\b\d+(?:st|nd|rd|th) Corner\b", body, re.I)),
        )
        print(
            "corner statistics rows:",
            len(re.findall(r"Corner Kicks", body, re.I)),
        )
        for label in ("Corner Kicks", "Total Corners", "Corner"):
            positions = [m.start() for m in re.finditer(label, body, re.I)]
            for pos in positions[:3]:
                fragment = re.sub(r"\\s+", " ", body[max(0, pos-300):pos+700])
                print(f"  HTML around {label!r}: {fragment[:1000]}")
    except Exception as exc:
        print(f"NowGoal ERROR: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    check_flashscore()
    check_nowgoal()

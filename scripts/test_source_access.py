#!/usr/bin/env python3
"""Second-stage public-page diagnostics for Flashscore mobile and NowGoal.

Checks whether match pages expose corner statistics in HTML or public page feeds.
Diagnostic only: no bot integration and no paid API/key.
"""
import re
from urllib.parse import urljoin

from curl_cffi import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

CORNER_TERMS = ("corner", "corners", "角球", "rohov", "rożn")
MATCH_LINK_RE = re.compile(
    r'''href=["']([^"']*(?:match|game|live|detail)[^"']*)["']''',
    re.I,
)


def get(url):
    return requests.get(
        url, headers=HEADERS, impersonate="chrome", timeout=20,
        allow_redirects=True,
    )


def report_page(label, response):
    body = response.text
    low = body.lower()
    hits = [term for term in CORNER_TERMS if term in low]
    print(
        f"{label}: HTTP {response.status_code}; final={response.url}; "
        f"bytes={len(response.content)}; corner_terms={hits or 'NONE'}"
    )
    return body


def check_flashscore():
    print("\n=== FLASHSCORE MOBILE ===")
    try:
        html = report_page("homepage", get("https://www.flashscore.mobi/"))
        ids = list(dict.fromkeys(re.findall(r"(?:mid=|/)([A-Za-z0-9]{8})(?:[/?&#]|$)", html)))
        print(f"Match IDs discovered in mobile HTML: {ids[:8] or 'NONE'}")
        # Try the public stats feed for IDs actually exposed by the page.
        for match_id in ids[:3]:
            url = f"https://global.flashscore.ninja/2/x/feed/df_st_1_{match_id}"
            try:
                r = get(url)
                text = r.text
                hits = [term for term in CORNER_TERMS if term in text.lower()]
                print(
                    f"stats_feed {match_id}: HTTP {r.status_code}; "
                    f"bytes={len(r.content)}; corner_terms={hits or 'NONE'}; "
                    f"sample={re.sub(r'\\s+', ' ', text[:240])!r}"
                )
            except Exception as exc:
                print(f"stats_feed {match_id}: ERROR {type(exc).__name__}: {exc}")
    except Exception as exc:
        print(f"Flashscore ERROR: {type(exc).__name__}: {exc}")


def check_nowgoal():
    print("\n=== NOWGOAL ===")
    try:
        html = report_page("homepage", get("https://nowgoal26.com/"))
        links = []
        for raw in MATCH_LINK_RE.findall(html):
            link = urljoin("https://nowgoal26.com/", raw.replace("&amp;", "&"))
            if link not in links and "javascript:" not in link:
                links.append(link)
        print(f"Candidate match/detail links: {links[:8] or 'NONE'}")
        for link in links[:3]:
            try:
                r = get(link)
                body = report_page(f"match_page {link}", r)
                # Show whether corner labels and numeric values coexist in page source.
                corner_lines = [
                    re.sub(r"\\s+", " ", line).strip()[:220]
                    for line in body.splitlines()
                    if any(term in line.lower() for term in CORNER_TERMS)
                ]
                print(f"  corner-related source fragments: {corner_lines[:5] or 'NONE'}")
            except Exception as exc:
                print(f"match_page ERROR {link}: {type(exc).__name__}: {exc}")
    except Exception as exc:
        print(f"NowGoal ERROR: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    check_flashscore()
    check_nowgoal()

#!/usr/bin/env python3
"""Check whether GitHub Actions runners can reach selected public score sites.

This is a connectivity diagnostic only. It does not feed or change the bot.
"""
from curl_cffi import requests

TEST_URLS = [
    "https://nowgoal26.com",
    "https://flashscore.mobi",
    "https://betsapi.com",
]


def main() -> None:
    for url in TEST_URLS:
        try:
            response = requests.get(
                url,
                impersonate="chrome",
                timeout=15,
                allow_redirects=True,
            )
            print(
                f"{url} -> Status: {response.status_code} "
                f"| Długość strony: {len(response.text)} "
                f"| URL końcowy: {response.url}"
            )
        except Exception as exc:
            print(f"{url} -> Błąd: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()

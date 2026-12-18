"""Check that every learning link in the syllabus still opens.

    python eval/tools/check_links.py

Requests each public page once (no resume data or personal details are sent) and prints
any link that fails or now redirects elsewhere, so the list in agentos/agents/links.py
can be fixed by hand. Pages move; run this now and then.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agentos.agents.links import all_links

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; link-checker)", "Accept": "text/html,*/*"}


def check(url: str) -> tuple[str, int | str, str]:
    try:
        with httpx.Client(follow_redirects=True, timeout=20, headers=HEADERS) as c:
            r = c.get(url)
        return url, r.status_code, str(r.url)
    except httpx.HTTPError as exc:
        return url, type(exc).__name__, ""


def main() -> int:
    links = all_links()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda lk: check(lk[1]), links))
    bad = moved = 0
    for (title, _), (url, status, final) in zip(links, results, strict=True):
        if status != 200:
            bad += 1
            print(f"FAIL {status}  {title}\n      {url}")
        elif final.rstrip("/").split("#")[0] != url.rstrip("/").split("#")[0]:
            moved += 1
            print(f"MOVED       {title}\n      {url}\n   -> {final}")
    print(f"\n{len(links)} links checked: {len(links) - bad} open, {bad} failed, {moved} redirected")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

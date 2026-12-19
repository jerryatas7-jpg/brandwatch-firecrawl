#!/usr/bin/env python3
"""BrandWatch — competitor page monitor powered by Firecrawl.

Scrapes competitor / brand pages to clean Markdown via the Firecrawl API,
keeps dated snapshots, and reports what actually changed: headline edits,
price moves, new/removed lines. Built for brand strategists and indie
builders who track competitor positioning without reading whole pages.

No third-party dependencies (Python 3.10+ stdlib only).

Usage:
    export FIRECRAWL_API_KEY="fc-..."        # from firecrawl.dev
    python3 brandwatch.py run watchlist.json
    python3 brandwatch.py demo               # offline demo, no key needed
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://api.firecrawl.dev/v2/scrape"

PRICE_RE = re.compile(
    r"(?:[$¥€£]\s?\d[\d,]*(?:\.\d{1,2})?|\d[\d,]*(?:\.\d{1,2})?\s?(?:USD|CNY|RMB|元|美元))"
)
HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)


# ---------------------------------------------------------------- scrape --

def scrape_markdown(url: str, api_key: str, timeout: int = 60) -> dict:
    """Return {'markdown': str, 'title': str} for one URL via Firecrawl."""
    payload = json.dumps({"url": url, "formats": ["markdown"]}).encode()
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"Firecrawl HTTP {e.code} for {url}: {detail}") from e
    data = body.get("data") or {}
    markdown = data.get("markdown") or ""
    if not markdown:
        raise RuntimeError(f"Firecrawl returned no markdown for {url}: {str(body)[:300]}")
    meta = data.get("metadata") or {}
    return {"markdown": markdown, "title": meta.get("title") or url}


# ----------------------------------------------------------------- model --

@dataclass
class Snapshot:
    name: str
    url: str
    title: str
    markdown: str
    taken_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.markdown.encode()).hexdigest()[:12]

    def headings(self) -> list[str]:
        return [h.strip() for h in HEADING_RE.findall(self.markdown)]

    def prices(self) -> list[str]:
        seen: list[str] = []
        for p in PRICE_RE.findall(self.markdown):
            p = re.sub(r"\s+", "", p)
            if p not in seen:
                seen.append(p)
        return seen


@dataclass
class Change:
    name: str
    url: str
    kind: str  # first_snapshot | unchanged | changed
    added_headings: list[str] = field(default_factory=list)
    removed_headings: list[str] = field(default_factory=list)
    added_prices: list[str] = field(default_factory=list)
    removed_prices: list[str] = field(default_factory=list)
    added_lines: int = 0
    removed_lines: int = 0
    diff_excerpt: str = ""


def diff_snapshots(old: Snapshot | None, new: Snapshot) -> Change:
    if old is None:
        return Change(new.name, new.url, "first_snapshot")
    if old.digest == new.digest:
        return Change(new.name, new.url, "unchanged")
    old_lines = old.markdown.splitlines()
    new_lines = new.markdown.splitlines()
    diff = list(
        difflib.unified_diff(old_lines, new_lines, lineterm="", n=1)
    )
    added = [l[1:].strip() for l in diff if l.startswith("+") and not l.startswith("+++")]
    removed = [l[1:].strip() for l in diff if l.startswith("-") and not l.startswith("---")]
    excerpt_lines = [l for l in (added[:6] + removed[:6]) if l]
    return Change(
        name=new.name,
        url=new.url,
        kind="changed",
        added_headings=sorted(set(new.headings()) - set(old.headings())),
        removed_headings=sorted(set(old.headings()) - set(new.headings())),
        added_prices=sorted(set(new.prices()) - set(old.prices())),
        removed_prices=sorted(set(old.prices()) - set(new.prices())),
        added_lines=len([l for l in added if l]),
        removed_lines=len([l for l in removed if l]),
        diff_excerpt="\n".join(excerpt_lines),
    )


# ----------------------------------------------------------------- store --

class SnapshotStore:
    """JSON file store: {name: {url,title,markdown,taken_at}}."""

    def __init__(self, path: Path):
        self.path = path
        self.data: dict = {}
        if path.exists():
            self.data = json.loads(path.read_text(encoding="utf-8"))

    def get(self, name: str) -> Snapshot | None:
        row = self.data.get(name)
        return Snapshot(**row) if row else None

    def put(self, snap: Snapshot) -> None:
        self.data[snap.name] = {
            "name": snap.name,
            "url": snap.url,
            "title": snap.title,
            "markdown": snap.markdown,
            "taken_at": snap.taken_at,
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )


# ---------------------------------------------------------------- report --

def render_report(changes: list[Change], when: str | None = None) -> str:
    when = when or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = [f"# BrandWatch report — {when}", ""]
    changed = [c for c in changes if c.kind == "changed"]
    out.append(
        f"**{len(changed)} changed** · "
        f"{sum(c.kind == 'unchanged' for c in changes)} unchanged · "
        f"{sum(c.kind == 'first_snapshot' for c in changes)} first snapshot"
    )
    out.append("")
    for c in changes:
        icon = {"changed": "🔥", "unchanged": "·", "first_snapshot": "🆕"}[c.kind]
        out.append(f"## {icon} {c.name}")
        out.append(f"<{c.url}>")
        out.append("")
        if c.kind == "first_snapshot":
            out.append("Baseline snapshot saved. Changes will show from the next run.")
        elif c.kind == "unchanged":
            out.append("No change since last snapshot.")
        else:
            if c.added_prices or c.removed_prices:
                out.append(
                    f"- **Prices:** {', '.join(c.removed_prices) or '—'} → "
                    f"{', '.join(c.added_prices) or '—'}"
                )
            for h in c.added_headings:
                out.append(f"- New heading: **{h}**")
            for h in c.removed_headings:
                out.append(f"- Removed heading: ~~{h}~~")
            out.append(f"- Lines: +{c.added_lines} / −{c.removed_lines}")
            if c.diff_excerpt:
                out.append("")
                out.append("```diff")
                out.append(c.diff_excerpt)
                out.append("```")
        out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------- cli --

def cmd_run(args: argparse.Namespace) -> int:
    api_key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if not api_key:
        print(
            "Set FIRECRAWL_API_KEY first (get a key at firecrawl.dev),\n"
            "or try the offline demo:  python3 brandwatch.py demo",
            file=sys.stderr,
        )
        return 2
    watchlist = json.loads(Path(args.watchlist).read_text(encoding="utf-8"))
    store = SnapshotStore(Path(args.store))
    changes: list[Change] = []
    for item in watchlist:
        name, url = item["name"], item["url"]
        print(f"Scraping {name}: {url}", file=sys.stderr)
        got = scrape_markdown(url, api_key)
        snap = Snapshot(name=name, url=url, title=got["title"], markdown=got["markdown"])
        changes.append(diff_snapshots(store.get(name), snap))
        store.put(snap)
    store.save()
    report = render_report(changes)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"Report written to {args.out}", file=sys.stderr)
    else:
        print(report)
    return 0


DEMO_OLD = """# Acme Analytics
## Pricing
Starter plan $49/month. Pro plan $99/month.
## Built for marketing teams
Dashboards your whole team will love.
"""
DEMO_NEW = """# Acme Analytics
## Pricing
Starter plan $39/month. Pro plan $119/month.
## Built for revenue teams
Dashboards your whole team will love.
## New: AI forecast alerts
Get pinged when pipeline slips.
"""


def cmd_demo(_args: argparse.Namespace) -> int:
    old = Snapshot("Acme (demo competitor)", "https://example.com/pricing",
                   "Acme Analytics", DEMO_OLD)
    new = Snapshot("Acme (demo competitor)", "https://example.com/pricing",
                   "Acme Analytics", DEMO_NEW)
    print(render_report([diff_snapshots(old, new)], when="demo (offline sample data)"))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="scrape watchlist via Firecrawl and diff")
    run.add_argument("watchlist", help="JSON list of {name, url}")
    run.add_argument("--store", default="snapshots.json")
    run.add_argument("--out", help="write report to this .md file")
    run.set_defaults(fn=cmd_run)
    demo = sub.add_parser("demo", help="offline demo with sample data, no key needed")
    demo.set_defaults(fn=cmd_demo)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

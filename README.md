# BrandWatch 🔥 — competitor page monitor powered by Firecrawl

Track what competitors actually change — pricing, positioning headlines,
new feature sections — without re-reading their whole website every week.

BrandWatch scrapes each watched page to clean Markdown with the
[Firecrawl](https://www.firecrawl.dev) API, keeps dated snapshots, and
diffs them into a short report: price moves first, headline changes second,
line-level diff last.

Built by a brand strategist in Zhengzhou, China, for the Firecrawl
Ambassadors Founding 100. 中文说明见文末。

## Why

Brand and marketing teams lose deals to changes they never saw: a rival
quietly drops its starter price, repositions from "marketing teams" to
"revenue teams", or ships an AI feature section overnight. Generic
uptime monitors tell you a page *changed*; BrandWatch tells you *what it
means* — prices and positioning, in one screen.

## Quick start

No dependencies. Python 3.10+.

```bash
# 1. Offline demo (sample data, no API key needed)
python3 brandwatch.py demo

# 2. Real run — get a free key at firecrawl.dev
export FIRECRAWL_API_KEY="fc-..."
cp examples/watchlist.json watchlist.json   # edit names + URLs
python3 brandwatch.py run watchlist.json --out report.md
```

First run saves a baseline snapshot per page. Every later run reports only
the changes. Schedule it with cron / GitHub Actions for a weekly digest:

```cron
0 9 * * 1  cd ~/brandwatch && FIRECRAWL_API_KEY=fc-... python3 brandwatch.py run watchlist.json --out report-$(date +\%F).md
```

## Example output

See [`examples/sample-report.md`](examples/sample-report.md):

```markdown
## 🔥 Acme (demo competitor)
- **Prices:** $49, $99 → $119, $39
- New heading: **Built for revenue teams**
- Removed heading: ~~Built for marketing teams~~
```

## How it works

1. `POST https://api.firecrawl.dev/v2/scrape` with `formats: ["markdown"]`
   — Firecrawl handles JS rendering, anti-bot, and boilerplate removal.
2. Snapshots are stored in `snapshots.json` (name → markdown + timestamp).
3. Diffing extracts headings (`#`–`###`) and prices (`$ ¥ € £`, `元`, `USD`…)
   separately from the raw line diff, so the report leads with signal.

## Roadmap

- [ ] Agent skill wrapper (Claude Code / Codex) — "check my competitors"
- [ ] Slack / WeChat webhook push on price changes only
- [ ] Chinese e-commerce price formats (¥, 元, 券后价) — in progress
- [ ] Multi-page crawl mode for docs/changelog sections

## Tests

```bash
python3 -m pytest tests/ -q
```

## 中文说明

BrandWatch 是一个竞品页面监控小工具：用 Firecrawl 把竞品的价格页、
首页抓成干净的 Markdown，存快照、做 diff，报告里先报价格变化、再报
定位标题变化（比如对方从「为营销团队而生」改成「为营收团队而生」），
最后附行级差异。零依赖，`python3 brandwatch.py demo` 可离线看示例；
填入自己的 `FIRECRAWL_API_KEY` 即可监控真实页面。适合品牌策略、
市场和独立开发者做竞品跟踪。

MIT License.

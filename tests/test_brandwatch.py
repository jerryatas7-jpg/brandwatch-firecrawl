import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from brandwatch import Snapshot, diff_snapshots, render_report  # noqa: E402

OLD = "# Acme\n## Pricing\nStarter $49/month, Pro ¥699/月.\n## For marketing teams\n"
NEW = "# Acme\n## Pricing\nStarter $39/month, Pro ¥799/月.\n## For revenue teams\n"


def snap(md):
    return Snapshot("Acme", "https://example.com", "Acme", md)


def test_first_snapshot():
    assert diff_snapshots(None, snap(OLD)).kind == "first_snapshot"


def test_unchanged():
    assert diff_snapshots(snap(OLD), snap(OLD)).kind == "unchanged"


def test_price_and_heading_change():
    c = diff_snapshots(snap(OLD), snap(NEW))
    assert c.kind == "changed"
    assert "$39" in c.added_prices and "$49" in c.removed_prices
    assert "¥799" in c.added_prices
    assert "For revenue teams" in c.added_headings
    assert "For marketing teams" in c.removed_headings


def test_report_renders():
    report = render_report([diff_snapshots(snap(OLD), snap(NEW))], when="test")
    assert "1 changed" in report and "$49" in report and "$39" in report

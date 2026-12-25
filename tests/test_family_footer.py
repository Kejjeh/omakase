"""The six NYC cuisine pages had no footer: a visitor on the pizza list could
reach no other site of the family, and they loaded ../family.js with no ?v=,
so a browser could keep an old copy after it changed (2026-12-09 audit)."""
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"
SITES = ["nyc-food/", "nyc-eats/", "nyc-restaurants/", "restaurant-week.html", "nyc-deals/", "nyc-health-grades/"]


@pytest.mark.parametrize("cuisine", ["omakase", "italian", "pizza", "ramen", "bagels", "dimsum"])
def test_cuisine_page_links_the_family(cuisine):
    html = (DOCS / cuisine / "index.html").read_text(encoding="utf-8")
    foot = html[html.index('<footer class="family">'):html.index("</footer>")]
    for site in SITES:
        assert site in foot, f"{cuisine} footer lacks {site}"
    assert 'src="../family.js?v=' in html

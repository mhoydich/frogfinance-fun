#!/usr/bin/env python3
"""
Writes robots.txt, sitemap.xml and llms.txt for frogfinance.fun (stdlib only, no network).
Run it after build_daily.py and build_wire.py: it lists whatever editions are on disk,
so a new morning adds itself.
"""
from __future__ import annotations
import json, os, subprocess
from datetime import datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(os.environ.get("FF_SITE_ROOT", Path(__file__).resolve().parents[1])).resolve()
SITE_URL = "https://frogfinance.fun"
RESEARCH = "01-research/"
PDF = RESEARCH + "Frog-Finance-No-01.pdf"
# Whole pages only. Each email.html repeats an edition and each share.html is a picture layout, so they stay out.
STANDING = ["crowd/", "return/", "02-social/", "desk/", "06-participate/", "07-production/"]


def editions(name: str) -> list[dict]:
    """The editions on disk, newest first."""
    found = [json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / name).glob("*/data.json")]
    return sorted(found, key=lambda e: e["date"], reverse=True)


def last_changed(path: str) -> str | None:
    """The day a page last changed: today if it has just been rebuilt, else the day of its last commit."""
    file = path + "index.html" if path == "" or path.endswith("/") else path
    def git(*args: str) -> str:
        done = subprocess.run(["git", "-C", str(ROOT), *args, "--", file], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else ""
    if not (ROOT / file).is_file():
        raise FileNotFoundError(file)
    if git("status", "--porcelain"):
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")
    stamp = git("log", "-1", "--format=%ct")
    return datetime.fromtimestamp(int(stamp), timezone.utc).date().isoformat() if stamp else None


def day(date: str) -> str:
    d = datetime.strptime(date, "%Y-%m-%d")
    return f"{d:%B} {d.day}, {d.year}"


def article(headline: str, about: str, path: str, published: str, image: str) -> str:
    """JSON-LD for one edition. It repeats what the page itself says: title, summary, time, picture, who made it."""
    return '<script type="application/ld+json">' + json.dumps({
        "@context": "https://schema.org", "@type": "Article", "headline": headline, "description": about,
        "url": f"{SITE_URL}/{path}", "datePublished": published, "image": image, "inLanguage": "en", "isAccessibleForFree": True,
        "author": {"@type": "Organization", "name": "Frog Finance", "url": SITE_URL + "/"},
        "publisher": {"@type": "Organization", "name": "Office Noun", "url": "https://officenoun.xyz/"},
    }, ensure_ascii=False).replace("<", "\\u003c") + "</script>"


def breadcrumbs(name: str, section: str, date: str | None = None) -> str:
    url = f"{SITE_URL}/{section}/"
    parts = [("Frog Finance", SITE_URL + "/"), (name, url)]
    if date:
        parts.append((date, url + date + "/"))
    items = [{"@type": "ListItem", "position": i, "name": title, "item": href}
             for i, (title, href) in enumerate(parts, 1)]
    data = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


def sitemap(daily: list[dict], wire: list[dict]) -> str:
    paths = ["", "daily/", *(f"daily/{e['date']}/" for e in daily),
             "wire/", *(f"wire/{e['date']}/" for e in wire), *STANDING]
    lines = []
    for path in paths:
        changed = last_changed(path)
        lines.append(f"  <url><loc>{escape(SITE_URL)}/{escape(path)}</loc>"
                     + (f"<lastmod>{changed}</lastmod>" if changed else "") + "</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(lines) + "\n</urlset>\n")


def llms(daily: list[dict], wire: list[dict]) -> str:
    def link(title: str, path: str, says: str) -> str:
        return f"- [{title}]({SITE_URL}/{path}): {says}"
    def newest(found: list[dict]) -> str:
        return f"Newest: No. {found[0]['issue_number']:02d}, {day(found[0]['date'])}." if found else ""
    return "\n".join([
        "# Frog Finance", "",
        "> A collector's market letter from Office Noun about digital art on Tezos and Ethereum, told with frogs.",
        "", "Office Noun collects the works covered here. Not financial advice.", "",
        "## Read", "",
        link("Issue 01: Same hat. Twenty times the price.", "",
             "a red fishing-hat Froggo sold for 500 tez and its blue-hat twin for 25. Every Froggos sale from December 1 to 28, "
             "and how three other Tezos portrait sets traded. Published December 28, 2026."),
        link("How many people?", "crowd/",
             "December 30, 2026. The wallet count is measured. The estimate of 175,000 people trading memecoins a day depends on adjustable assumptions."),
        link("Who came back?", "return/",
             "all 123 sales in our October, November and December 2026 samples of four Tezos portrait sets, "
             "with receipts, and which buyer addresses returned."),
        link("Daily tape", "daily/",
             f"lowest asks, owners and new sales for Froggos, Tezzardz, Ottez and NEONZ. {newest(daily)}"),
        link("Morning wire", "wire/",
             f"pump.fun and PumpSwap volume, and pool figures for the coin desks Office Noun runs. {newest(wire)}"),
        link("Interactive desk", "desk/", "the two fishing hats and a lunch break on Turf."),
        link("Art archive", "07-production/", "105 portraits, shops and plots with credits and sources."),
        link("Both threads", "02-social/", "twenty posts with a plain text view."),
        link("Issue 01 as a PDF", PDF, "twelve pages."),
        link("The 500-tez frog, as a thread", "02-social/01-froggos/thread.md", "ten posts, plain text."),
        link("Dream Street and Turf, as a thread", "02-social/02-city/thread.md", "ten posts, plain text."),
        link("Draw the shop next door", "06-participate/", "a 32 by 32 pixel editor that runs in the browser."), "",
        "## Data", "",
        link("Wallet counts and estimates", "crowd/data.json", "December 30 snapshot with low, base and high estimates, in JSON."),
        link("Portrait sales", RESEARCH + "portrait-sales.csv", "one row per sale for the 123 sales, with a receipt for each."),
        link("Froggos sales in 2026", RESEARCH + "froggos-sales-2026.csv", "one row per sale, with a receipt for each."),
        link("How we counted", RESEARCH + "method.md", "sources, time windows and what was left out."),
        link("Latest daily tape", "daily/latest.json", "JSON. fetched_utc says when it was read."),
        link("Latest morning wire", "wire/latest.json", "JSON. fetched_utc says when it was read."),
        link("Returning buyers", "daily/return.json", "JSON. The last 28 days against the 28 before."), "",
        "## Feeds", "",
        link("RSS", "feed.xml", "every edition."),
        link("JSON Feed", "feed.json", "the same editions."),
        link("Morning wire RSS", "wire/feed.xml", "the wire alone."),
        link("Returning buyers RSS", "daily/return.xml", "an item only when the counts change."), "",
        "## Reading the numbers", "",
        "- Prices describe past sales or asks at the time of the dated snapshot.",
        "- Office Noun runs this letter, holds works and coins it covers and earns creator fees where they apply.",
        "- Counts are of addresses. One person can use several.",
        "- The artists are independent: lucas made Froggos, Meganeko1991 made Dream Street, Turf made the plots.",
        "- [Office Noun links](https://officenoun.fun/links/): the publisher’s official addresses.", "",
    ])


ROBOTS = f"""# Frog Finance, a collector's market letter from Office Noun.
# A short guide to the site: {SITE_URL}/llms.txt
User-agent: *
Allow: /

Sitemap: {SITE_URL}/sitemap.xml
"""


def main() -> None:
    daily, wire = editions("daily"), editions("wire")
    (ROOT / "robots.txt").write_text(ROBOTS, encoding="utf-8")
    (ROOT / "llms.txt").write_text(llms(daily, wire), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(sitemap(daily, wire), encoding="utf-8")
    print(json.dumps({"daily": len(daily), "wire": len(wire)}))


if __name__ == "__main__":
    main()

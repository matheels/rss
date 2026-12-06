#!/usr/bin/env python3
"""Rebuild an RSS feed for dapenti.com from its public homepage.

The site's own RSS (https://www.dapenti.com/blog/rss2.asp) stopped updating
around 2026-11-29 while the homepage keeps publishing. This script scrapes
the homepage and emits a standards-compliant RSS 2.0 feed.

Item dates are derived from:
  1. a date embedded in the title (e.g. 【喷嚏图卦20261206】), or
  2. anchors taken from the site's stale RSS files (article id -> pubDate),
     interpolated by article id so older items keep sensible dates.

Output: public/dapenti/feed.xml (relative to the repository root).
"""

import email.utils
import html
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

SITE = "https://www.dapenti.com"
INDEX_URL = SITE + "/blog/index.asp"
RSS_URLS = [
    SITE + "/blog/rss2.asp",
    SITE + "/blog/rss2.asp?name=xilei",
]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "public", "dapenti", "feed.xml")
SELF_URL = "https://matheels.github.io/rss/dapenti/feed.xml"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

ITEM_RE = re.compile(r"<a href=more\.asp\?name=([A-Za-z0-9_]+)&id=(\d+) title='([^']*)'")
DATE_RE = re.compile(r"(20\d{2})(\d{2})(\d{2})")
ITEM_LINK_RE = re.compile(r"<link>(?:<!\[CDATA\[)?([^<]*(?:more\.asp|\?name=)[^<]*?)(?:\]\]>)?</link>")
ID_IN_LINK_RE = re.compile(r"[?&](?:amp;)?id=(\d+)")
PUBDATE_RE = re.compile(r"<pubDate>(?:<!\[CDATA\[)?([^<]*?)(?:\]\]>)?</pubDate>")
LIMIT = 50
TZ = timezone(timedelta(hours=8))


def fetch(url, referer=None):
    headers = {
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    for enc in ("gbk", "gb18030", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("gb18030", "ignore")


def parse_date(text):
    text = text.strip()
    try:
        dt = email.utils.parsedate_to_datetime(text)
        if dt is not None:
            return dt.astimezone(TZ)
    except (TypeError, ValueError):
        pass
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})\s+(\d{2}):(\d{2}):(\d{2})", text)
    if m:
        months = {m3: i for i, m3 in enumerate(
            ["jan", "feb", "mar", "apr", "may", "jun",
             "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
        mon = months.get(m.group(2).lower()[:3])
        if mon:
            return datetime(int(m.group(3)), mon, int(m.group(1)),
                            int(m.group(4)), int(m.group(5)), int(m.group(6)), tzinfo=TZ)
    return None


def title_date(title):
    m = DATE_RE.search(title)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if 2000 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31:
        return datetime(y, mo, d, 8, 0, 0, tzinfo=TZ)
    return None


def parse_index(text):
    seen = {}
    for m in ITEM_RE.finditer(text):
        name, ident, title = m.group(1), m.group(2), html.unescape(m.group(3)).strip()
        if not title or ident in seen:
            continue
        seen[ident] = {
            "id": ident,
            "name": name,
            "title": title,
            "link": f"{SITE}/blog/more.asp?name={name}&id={ident}",
        }
    return sorted(seen.values(), key=lambda x: int(x["id"]), reverse=True)


def collect_anchors():
    """article id -> datetime, harvested from the site's (stale) RSS files."""
    anchors = {}
    for url in RSS_URLS:
        try:
            text = fetch(url, referer=INDEX_URL)
        except Exception as exc:  # noqa: BLE001 - anchors are best effort
            print(f"WARN: cannot fetch anchor source {url}: {exc}", file=sys.stderr)
            continue
        chunk = text
        for block in re.findall(r"<item\b.*?</item>", chunk, re.S):
            link_m = ITEM_LINK_RE.search(block)
            date_m = PUBDATE_RE.search(block)
            if not (link_m and date_m):
                continue
            id_m = ID_IN_LINK_RE.search(html.unescape(link_m.group(1)))
            dt = parse_date(date_m.group(1))
            if id_m and dt:
                anchors.setdefault(int(id_m.group(1)), dt)
    return anchors


def build_date_resolver(anchors):
    items = sorted(anchors.items())
    known = dict(items)
    avg_rate = 0.0
    if len(items) >= 2:
        (id_lo, dt_lo), (id_hi, dt_hi) = items[0], items[-1]
        if id_hi > id_lo:
            avg_rate = (dt_hi - dt_lo).total_seconds() / (id_hi - id_lo)

    def resolve(ident, title):
        tdt = title_date(title)
        iid = int(ident)
        if iid in known:
            return known[iid]
        if tdt is not None:
            return tdt
        if not items:
            return None
        lo = None
        hi = None
        for aid, adt in items:
            if aid <= iid:
                lo = (aid, adt)
            if aid >= iid and hi is None:
                hi = (aid, adt)
        if lo and hi and hi[0] > lo[0]:
            frac = (iid - lo[0]) / (hi[0] - lo[0])
            return lo[1] + timedelta(seconds=(hi[1] - lo[1]).total_seconds() * frac)
        if avg_rate:
            base = lo or hi
            return base[1] + timedelta(seconds=(iid - base[0]) * avg_rate)
        return None

    return resolve


def build_rss(items, resolve):
    now = datetime.now(TZ)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "<channel>",
        "<title>喷嚏网</title>",
        f"<link>{SITE}/blog/index.asp</link>",
        "<description>喷嚏网首页（自建 RSS，源站 RSS 已停更）</description>",
        "<language>zh-cn</language>",
        f"<lastBuildDate>{format_datetime(now)}</lastBuildDate>",
        f'<atom:link href="{SELF_URL}" rel="self" type="application/rss+xml"/>',
    ]
    for rank, it in enumerate(items[:LIMIT]):
        dt = resolve(it["id"], it["title"])
        if dt is None or dt > now:
            # no reliable date (or extrapolated into the future): keep the
            # timeline ordered without pretending old posts are brand new
            dt = now - timedelta(minutes=5 * rank)
        out.append("<item>")
        out.append(f"<title>{html.escape(it['title'])}</title>")
        out.append(f"<link>{html.escape(it['link'])}</link>")
        out.append(f'<guid isPermaLink="true">{html.escape(it["link"])}</guid>')
        out.append(f"<pubDate>{format_datetime(dt)}</pubDate>")
        out.append(f"<category>{html.escape(it['name'])}</category>")
        out.append("</item>")
    out += ["</channel>", "</rss>", ""]
    return "\n".join(out)


def main():
    index_text = fetch(INDEX_URL, referer=SITE + "/blog/")
    items = parse_index(index_text)
    if not items:
        print("ERROR: no items parsed from index", file=sys.stderr)
        return 1
    anchors = collect_anchors()
    for it in items:
        td = title_date(it["title"])
        if td is not None:
            anchors.setdefault(int(it["id"]), td)
    resolve = build_date_resolver(anchors)
    xml = build_rss(items, resolve)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(xml)
    print(f"OK: wrote {OUT} ({min(len(items), LIMIT)} items, {len(anchors)} anchors, "
          f"newest id {items[0]['id']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

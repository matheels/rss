#!/usr/bin/env python3
"""Build an RSS 2.0 feed for www.gndown.com (绿软小站) from its homepage list.

The site disabled its own RSS (/feed/ returns HTTP 410 Gone), so this script
reads the public listing pages (/, /page/2, ...) and rebuilds a feed.

Output: public/gndown/feed.xml (relative to the repository root).
"""

import html
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

SITE = "https://www.gndown.com"
PAGES = [SITE + "/"] + [f"{SITE}/page/{n}" for n in range(2, 6)]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "public", "gndown", "feed.xml")
SELF_URL = "https://matheels.github.io/rss/gndown/feed.xml"
LIMIT = 50
TZ = timezone(timedelta(hours=8))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

ARTICLE_RE = re.compile(r'<article[^>]*class="excerpt[^"]*"[^>]*>.*?</article>', re.S)
LINK_RE = re.compile(r'<h2>\s*<a[^>]*href="([^"]+)"[^>]*title="([^"]*)"[^>]*>', re.S)
NOTE_RE = re.compile(r'<p class="note">(.*?)</p>', re.S)
TIME_RE = re.compile(r"<time>([^<]*)</time>")
CAT_RE = re.compile(r'<a class="cat"[^>]*>(.*?)</a>', re.S)
THUMB_RE = re.compile(r'data-src="([^"]+)"')
TAG_RE = re.compile(r"<[^>]+>")


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    for enc in ("utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def strip_tags(text):
    return html.unescape(TAG_RE.sub("", text or "")).strip()


def parse_page(text):
    items = []
    for block in ARTICLE_RE.findall(text):
        m = LINK_RE.search(block)
        if not m:
            continue
        url, title_attr = m.group(1), m.group(2)
        title = html.unescape(title_attr).strip()
        for suffix in ("-绿软小站", "_绿软小站"):
            if title.endswith(suffix):
                title = title[: -len(suffix)].strip()
        note = NOTE_RE.search(block)
        time_m = TIME_RE.search(block)
        cat_m = CAT_RE.search(block)
        thumb_m = THUMB_RE.search(block)
        items.append({
            "link": url,
            "title": title,
            "note": strip_tags(note.group(1)) if note else "",
            "date": time_m.group(1).strip() if time_m else "",
            "cat": strip_tags(cat_m.group(1)) if cat_m else "",
            "thumb": thumb_m.group(1) if thumb_m else "",
            "sticky": "excerpt-sticky" in block,
        })
    return items


def parse_date(value):
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", value or "")
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                        12, 0, 0, tzinfo=TZ)
    except ValueError:
        return None


def build_rss(items):
    now = datetime.now(TZ)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "<channel>",
        "<title>绿软小站</title>",
        f"<link>{SITE}/</link>",
        "<description>绿软小站（自建 RSS，源站已关闭 RSS）</description>",
        "<language>zh-cn</language>",
        f"<lastBuildDate>{format_datetime(now)}</lastBuildDate>",
        f'<atom:link href="{SELF_URL}" rel="self" type="application/rss+xml"/>',
    ]
    for rank, it in enumerate(items):
        dt = parse_date(it["date"]) or (now - timedelta(minutes=10 * rank))
        parts = []
        if it["thumb"]:
            parts.append(f'<p><img src="{html.escape(it["thumb"], quote=True)}" /></p>')
        if it["note"]:
            parts.append(f"<p>{html.escape(it['note'])}</p>")
        if it["cat"]:
            parts.append(f"<p>分类：{html.escape(it['cat'])}</p>")
        parts.append(f'<p><a href="{html.escape(it["link"], quote=True)}">阅读原文</a></p>')
        description = "".join(parts)
        out.append("<item>")
        out.append(f"<title>{html.escape(it['title'])}</title>")
        out.append(f"<link>{html.escape(it['link'])}</link>")
        out.append(f'<guid isPermaLink="true">{html.escape(it["link"])}</guid>')
        out.append(f"<pubDate>{format_datetime(dt)}</pubDate>")
        if it["cat"]:
            out.append(f"<category>{html.escape(it['cat'])}</category>")
        out.append(f"<description>{html.escape(description)}</description>")
        out.append("</item>")
    out += ["</channel>", "</rss>", ""]
    return "\n".join(out)


def main():
    seen = {}
    for page_url in PAGES:
        try:
            text = fetch(page_url)
        except Exception as exc:  # noqa: BLE001
            print(f"WARN: page failed {page_url}: {exc}", file=sys.stderr)
            continue
        for it in parse_page(text):
            if it["link"] not in seen:
                seen[it["link"]] = it
        if len(seen) >= LIMIT:
            break
    items = list(seen.values())[:LIMIT]
    if not items:
        print("ERROR: no items parsed", file=sys.stderr)
        return 1
    xml = build_rss(items)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(xml)
    print(f"OK: wrote {OUT} ({len(items)} items, newest: {items[0]['title'][:30]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

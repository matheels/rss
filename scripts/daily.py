#!/usr/bin/env python3
"""One-item daily feed: three fixed URLs, GUID changes daily (Asia/Shanghai)."""

import html
import os
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

URLS = [
    "https://vpsdeer.com/plans?region=JP",
    "https://akile.ai/zh-cn/shop/server",
    "https://stock.vpsknow.com",
]
TZ = timezone(timedelta(hours=8))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "public", "daily", "feed.xml")
SELF = "https://matheels.github.io/rss/daily/feed.xml"


def main():
    now = datetime.now(TZ)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    guid = "daily-" + day.strftime("%Y-%m-%d")
    body = "<br/>".join(
        f'<a href="{html.escape(u, quote=True)}">{html.escape(u)}</a>' for u in URLS
    )
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>每天</title>
    <link>{html.escape(URLS[0])}</link>
    <description>每天要看的三个地址</description>
    <language>zh-CN</language>
    <lastBuildDate>{format_datetime(now)}</lastBuildDate>
    <atom:link xmlns:atom="http://www.w3.org/2005/Atom" href="{SELF}" rel="self" type="application/rss+xml"/>
    <item>
      <title>每天</title>
      <link>{html.escape(URLS[0])}</link>
      <guid isPermaLink="false">{guid}</guid>
      <pubDate>{format_datetime(day)}</pubDate>
      <description><![CDATA[{body}]]></description>
    </item>
  </channel>
</rss>
'''
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(xml)
    print(f"wrote {OUT} guid={guid}")


if __name__ == "__main__":
    main()

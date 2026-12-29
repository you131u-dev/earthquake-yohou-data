#!/usr/bin/env python3
"""Collect recent volcano-related JMA bulletins from the public Atom long feed."""
from __future__ import annotations

import json
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

FEED_URL = "https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml"
SOURCE_URL = "https://xml.kishou.go.jp/xmlpull"
ATOM = "{http://www.w3.org/2005/Atom}"
VOLCANO_TERMS = ("火山", "噴火", "降灰")
VOLCANO_REGIONS = {
    "北海道": ("アトサヌプリ", "雌阿寒岳", "大雪山", "十勝岳", "樽前山", "倶多楽", "有珠山", "北海道駒ヶ岳", "恵山", "知床硫黄山", "羅臼山"),
    "東北": ("岩木山", "八甲田山", "十和田", "秋田焼山", "岩手山", "秋田駒ヶ岳", "鳥海山", "栗駒山", "蔵王山", "吾妻山", "安達太良山", "磐梯山"),
    "関東": ("那須岳", "日光白根山", "草津白根山", "浅間山", "伊豆大島", "新島", "神津島", "三宅島", "八丈島", "青ヶ島", "箱根山", "富士山"),
    "中部": ("新潟焼山", "焼岳", "アカンダナ山", "乗鞍岳", "御嶽山", "白山"),
    "九州・沖縄": ("九重山", "阿蘇山", "雲仙岳", "霧島山", "桜島", "薩摩硫黄島", "口永良部島", "諏訪之瀬島", "硫黄鳥島"),
}


def classify_region(title: str) -> str | None:
    matches = [region for region, names in VOLCANO_REGIONS.items()
               if any(name in title for name in names)]
    return matches[0] if len(matches) == 1 else None


def parse_feed(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    entries = []
    for entry in root.findall(f"{ATOM}entry"):
        title = (entry.findtext(f"{ATOM}title") or "").strip()
        if not title or not any(term in title for term in VOLCANO_TERMS):
            continue
        updated = (entry.findtext(f"{ATOM}updated") or
                   entry.findtext(f"{ATOM}published") or "").strip()
        link = ""
        for node in entry.findall(f"{ATOM}link"):
            if node.attrib.get("rel") in (None, "alternate") and node.attrib.get("href"):
                link = node.attrib["href"]
                break
        if not link:
            continue
        entries.append({
            "title": title,
            "updated": updated,
            "url": link,
            "region": classify_region(title),
        })
    entries.sort(key=lambda item: item["updated"], reverse=True)
    return entries


def fetch_feed() -> bytes:
    request = urllib.request.Request(
        FEED_URL,
        headers={"User-Agent": "EarthquakeYohouLab/1.0 (public-data research)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def main() -> None:
    entries = parse_feed(fetch_feed())
    dataset = {
        "schema_version": 1,
        "source": "気象庁防災情報XML・地震火山情報（長期フィード）",
        "source_url": FEED_URL,
        "guide_url": SOURCE_URL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "feed_retention_note": "長期フィードは毎時更新され、数日間の電文を掲載。",
        "interpretation": "火山関連の発表タイトルを抽出した一覧。該当発表がないことは火山活動がないことを意味しない。地域を特定できない発表はregion=null。",
        "entries": entries,
    }
    output = Path("data/processed/jma_volcano_bulletins.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(entries)} JMA volcano-related bulletins to {output}")


if __name__ == "__main__":
    main()

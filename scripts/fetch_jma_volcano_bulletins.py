#!/usr/bin/env python3
"""Collect identifiable volcano-related JMA bulletins from the public Atom feed."""
from __future__ import annotations

import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

FEED_URL = "https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml"
SOURCE_URL = "https://xml.kishou.go.jp/xmlpull"
ATOM = "{http://www.w3.org/2005/Atom}"
VOLCANO_TERMS = ("火山", "噴火")
DETAIL_TITLE_TERMS = ("噴火に関する火山観測報", "火山の状況に関する解説情報", "噴火警報", "噴火予報", "火山活動解説資料", "火山現象に関する海上警報")
VOLCANO_REGIONS = {
    "北海道": ("アトサヌプリ", "雌阿寒岳", "大雪山", "十勝岳", "樽前山", "倶多楽", "有珠山", "北海道駒ヶ岳", "恵山", "知床硫黄山", "羅臼山", "摩周"),
    "東北": ("岩木山", "八甲田山", "十和田", "秋田焼山", "岩手山", "秋田駒ヶ岳", "鳥海山", "栗駒山", "蔵王山", "吾妻山", "安達太良山", "磐梯山"),
    "関東": ("那須岳", "日光白根山", "草津白根山", "伊豆大島", "新島", "神津島", "三宅島", "八丈島", "青ヶ島", "箱根山"),
    "中部": ("新潟焼山", "焼岳", "アカンダナ山", "乗鞍岳", "御嶽山", "白山", "富士山"),
    "九州・沖縄": ("九重山", "阿蘇山", "雲仙岳", "霧島山", "桜島", "薩摩硫黄島", "口永良部島", "諏訪之瀬島", "硫黄鳥島"),
}


def identify_volcano(text: str) -> tuple[str | None, str | None]:
    matches = [(name, region) for region, names in VOLCANO_REGIONS.items()
               for name in names if name in text]
    unique_names = {name for name, _ in matches}
    unique_regions = {region for _, region in matches}
    if len(unique_names) == 1 and len(unique_regions) == 1:
        return next(iter(unique_names)), next(iter(unique_regions))
    return None, None


def fetch_xml_text(url: str) -> str:
    if not url.startswith("https://www.data.jma.go.jp/developer/xml/data/"):
        return ""
    request = urllib.request.Request(
        url, headers={"User-Agent": "EarthquakeYohouLab/1.0 (public-data research)"}
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        root = ET.fromstring(response.read())
    return " ".join(part.strip() for part in root.itertext() if part and part.strip())


def parse_feed(xml_bytes: bytes, detail_fetcher=fetch_xml_text) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    candidates = []
    for entry in root.findall(f"{ATOM}entry"):
        title = (entry.findtext(f"{ATOM}title") or "").strip()
        if not title or not any(term in title for term in VOLCANO_TERMS):
            continue
        # Routine ash forecasts are frequent and do not identify a volcano in
        # their feed title; they are not useful as a precursor-verification item.
        if "降灰予報" in title:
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
        volcano, region = identify_volcano(title)
        candidates.append({
            "title": title, "updated": updated, "url": link,
            "volcano_name": volcano, "region": region,
            "_needs_detail": volcano is None and any(term in title for term in DETAIL_TITLE_TERMS),
        })
    candidates.sort(key=lambda item: item["updated"], reverse=True)
    # Only fetch the newest 15 detailed notices whose title does not identify
    # the volcano. This avoids downloading every linked bulletin in the feed.
    detail_count = 0
    for item in candidates:
        if item.pop("_needs_detail") and detail_count < 15:
            detail_count += 1
            try:
                volcano, region = identify_volcano(detail_fetcher(item["url"]))
                item["volcano_name"] = volcano
                item["region"] = region
            except (OSError, ET.ParseError, TimeoutError, ValueError):
                # Keep the official title/link but do not guess a region.
                pass
    return candidates[:30]


def fetch_feed() -> bytes:
    request = urllib.request.Request(
        FEED_URL, headers={"User-Agent": "EarthquakeYohouLab/1.0 (public-data research)"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def main() -> None:
    entries = parse_feed(fetch_feed())
    dataset = {
        "schema_version": 2,
        "source": "気象庁防災情報XML・地震火山情報（長期フィード）",
        "source_url": FEED_URL,
        "guide_url": SOURCE_URL,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "feed_retention_note": "長期フィードは毎時更新され、数日間の電文を掲載。",
        "interpretation": "重要な火山関連発表のタイトル・原文リンクを抽出。詳細XMLから火山名を特定できた場合のみ地方分類。該当発表がないことは火山活動がないことを意味しない。",
        "entries": entries,
    }
    output = Path("data/processed/jma_volcano_bulletins.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(entries)} filtered JMA volcano-related bulletins to {output}")


if __name__ == "__main__":
    main()

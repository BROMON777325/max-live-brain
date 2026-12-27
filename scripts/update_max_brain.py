import email.utils
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

PHT = timezone(timedelta(hours=8))  # Asia/Manila

FEEDS = {
    "ph_news": (
        "https://news.google.com/rss?hl=en-PH&gl=PH&ceid=PH:en",
        6,
    ),
    "world_news": (
        "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-PH&gl=PH&ceid=PH:en",
        6,
    ),
    "ph_economy_watch": (
        "https://news.google.com/rss/search?q=(Philippines+peso+OR+fuel+OR+poultry+OR+chicken+OR+PAGASA)+when:2d&hl=en-PH&gl=PH&ceid=PH:en",
        5,
    ),
}

STATIC_NOTES = {
    "ai_model_notes": [
        "Prefer active Groq/OpenRouter models; iwasan ang retired model IDs.",
        "Panatilihing maikli ang injected search context para tipid sa free-tier TPM.",
    ],
    "app_announcements": [
        "Standard Buyer Edition OTA feed active."
    ],
    "deprecated_models": [
        "groq/compound"
    ],
}


def clean_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def format_pub_date(raw_date: str) -> str:
    if not raw_date:
        return ""
    try:
        dt = email.utils.parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(PHT).strftime("%Y-%m-%d %I:%M %p PHT")
    except Exception:
        return clean_text(raw_date)


def fetch_rss(url: str, limit: int) -> list[dict]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; MaxLiveBrainBot/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_bytes = resp.read()

    root = ET.fromstring(xml_bytes)
    items = []
    seen = set()

    for node in root.findall("./channel/item"):
        title = clean_text(node.findtext("title", ""))
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        items.append({
            "title": title,
            "published_pht": format_pub_date(node.findtext("pubDate", "")),
            "link": clean_text(node.findtext("link", "")),
        })
        if len(items) >= limit:
            break
    return items


def build_prompt_digest(updated_str: str, sections: dict) -> str:
    lines = [
        f"CURRENT DATE REF (PHT): {updated_str}",
        "RULE: Always trust device Live PH Clock over any static Last Built-in Stamp.",
    ]
    labels = {
        "ph_news": "PH NEWS",
        "world_news": "WORLD NEWS",
        "ph_economy_watch": "PH ECONOMY/WEATHER/AGRI",
    }
    for key, label in labels.items():
        rows = sections.get(key, [])
        if not rows:
            continue
        lines.append(f"\n[{label}]")
        for row in rows:
            date_tag = f" ({row['published_pht']})" if row.get("published_pht") else ""
            lines.append(f"- {row['title']}{date_tag}")
    return "\n".join(lines)[:2400]


def main() -> None:
    now_pht = datetime.now(PHT)
    updated_str = now_pht.strftime("%A, %B %d, %Y %I:%M %p PHT")

    out_path = Path("max_brain_live.json")
    prev_data = {}
    if out_path.exists():
        try:
            prev_data = json.loads(out_path.read_text(encoding="utf-8"))
        except Exception:
            prev_data = {}

    sections = {}
    errors = []
    for key, (url, limit) in FEEDS.items():
        try:
            sections[key] = fetch_rss(url, limit)
        except Exception as exc:
            errors.append(f"{key}: {exc}")
            sections[key] = prev_data.get(key, [])

    payload = {
        "schema_version": "1.0",
        "last_updated_pht": updated_str,
        "last_updated_iso": now_pht.isoformat(),
        "date_rule": "Gamitin laging device Live PH Clock bilang petsa ngayon; fallback lang ito kung offline.",
        "ph_news": sections["ph_news"],
        "world_news": sections["world_news"],
        "ph_economy_watch": sections["ph_economy_watch"],
        "ai_model_notes": STATIC_NOTES["ai_model_notes"],
        "app_announcements": STATIC_NOTES["app_announcements"],
        "deprecated_models": STATIC_NOTES["deprecated_models"],
        "prompt_digest": build_prompt_digest(updated_str, sections),
        "sync_errors": errors,
    }

    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Updated max_brain_live.json at {updated_str} (errors={len(errors)})")


if __name__ == "__main__":
    main()
import email.utils
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

PHT = timezone(timedelta(hours=8))  # Asia/Manila
MAX_TITLE_LEN = 180

FEEDS = [
    (
        "PH NEWS",
        "PH Top News",
        "https://news.google.com/rss?hl=en-PH&gl=PH&ceid=PH:en",
        5,
    ),
    (
        "WORLD NEWS",
        "World Top News",
        "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-PH&gl=PH&ceid=PH:en",
        5,
    ),
    (
        "PH WATCH",
        "PH Economy, Fuel, Agri & Weather",
        "https://news.google.com/rss/search?q=(Philippines+peso+OR+fuel+OR+poultry+OR+chicken+OR+PAGASA)+when:2d&hl=en-PH&gl=PH&ceid=PH:en",
        4,
    ),
]

NOISE_PATTERNS = re.compile(
    r"("
    r"coingecko|coinmarketcap|coinbase|binance|kucoin|bybit|kraken|dexscreener|"
    r"currency\s+converter|price\s+in\s+philippine\s+peso|exchange\s+rate\s+calculator|"
    r"\b(dex|btc|eth|sol|usdt|usdc|xrp|doge|bnb)\s+to\s+php\b|"
    r"\blive\s+(crypto\s+)?chart\b|\bprice\s+prediction\b|"
    r"-\s*facebook\s*$|\|\s*facebook\s*$"
    r")",
    re.IGNORECASE,
)


def clean_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = (
        text.replace("\u2192", "->")
        .replace("\u279c", "->")
        .replace("\u25b8", "->")
        .replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    return re.sub(r"\s+", " ", text).strip()


def is_noise_title(title: str) -> bool:
    return bool(NOISE_PATTERNS.search(title))


def format_pub_tag(raw_date: str) -> str:
    if not raw_date:
        return ""
    try:
        dt = email.utils.parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_pht = dt.astimezone(PHT)
        return f"{dt_pht.strftime('%b')} {dt_pht.day}"
    except Exception:
        return ""


def fetch_rss_summary(url: str, limit: int, max_chars: int = 650) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; MaxLiveBrainBot/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_bytes = resp.read()

    root = ET.fromstring(xml_bytes)
    parts = []
    seen = set()

    for node in root.findall("./channel/item"):
        title = clean_text(node.findtext("title", ""))
        if not title or len(title) > MAX_TITLE_LEN or is_noise_title(title):
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        pub_tag = format_pub_tag(node.findtext("pubDate", ""))
        entry = f"[{pub_tag}] {title}" if pub_tag else title
        parts.append(entry)
        if len(parts) >= limit:
            break

    chosen = []
    current_len = 0
    for entry in parts:
        sep = 3 if chosen else 0
        if current_len + sep + len(entry) <= max_chars:
            chosen.append(entry)
            current_len += sep + len(entry)
        else:
            break

    if not chosen and parts:
        return parts[0][: max_chars - 3].rstrip() + "..."
    return " | ".join(chosen)


def main() -> None:
    now_pht = datetime.now(PHT)
    updated_date = now_pht.strftime("%Y-%m-%d")
    hour_12 = now_pht.strftime("%I").lstrip("0") or "12"
    short_date = f"{now_pht.strftime('%b')} {now_pht.day}, {now_pht.year}"
    short_ts = f"{short_date} {hour_12}:{now_pht.strftime('%M %p')} PHT"

    out_path = Path("max_brain_live.json")
    prev_by_tag = {}
    if out_path.exists():
        try:
            prev_data = json.loads(out_path.read_text(encoding="utf-8"))
            if isinstance(prev_data, dict):
                for item in prev_data.get("latestFeatures", []):
                    if isinstance(item, dict) and item.get("tag") and item.get("details"):
                        prev_by_tag[item["tag"]] = str(item["details"])
        except Exception:
            prev_by_tag = {}

    latest_features = [
        {
            "tag": "Hub 50",
            "title": "MAX Rider Co-Pilot",
            "details": "Kita & Gastos tracker, Motor Guard, Templates, Offline PH Hotlines.",
            "adminOnly": False,
        },
        {
            "tag": "UI Guide",
            "title": "Personal Memory & OTA Sync Path",
            "details": "Iisang menu button: left menu -> 'MAX Live Brain, Memory & OTA Sync'. Tab 1: 'My Memory' (local lang sa phone). Tab 2: 'OTA Live Sync' -> 'Sync Now' (shared news/updates).",
            "adminOnly": False,
        },
        {
            "tag": "TAGLISH RULE",
            "title": "Smart Taglish & Accuracy",
            "details": "Think logically first. Use simple, natural Taglish (no deep/literal Tagalog or invented words; no Spanish/Portuguese). Keep proper nouns, code, quotes, and technical terms in English.",
            "adminOnly": False,
        },
        {
            "tag": "NEWS RULE",
            "title": "Live Brain News Formatting",
            "details": "Keep English RSS headlines and sources verbatim; huwag literal isalin sa Tagalog. Separate PH NEWS, WORLD NEWS, and PH WATCH with no duplicates. Sabihing galing sa Live Brain cache.",
            "adminOnly": False,
        },
    ]

    for tag, title_prefix, url, limit in FEEDS:
        try:
            summary = fetch_rss_summary(url, limit)
            if not summary:
                summary = prev_by_tag.get(tag, "Walang bagong headline sa ngayon.")
        except Exception:
            summary = prev_by_tag.get(tag, "Temporary RSS fetch error; retry on next sync.")

        latest_features.append({
            "tag": tag,
            "title": f"{title_prefix} ({short_date})",
            "details": summary,
            "adminOnly": False,
        })

    payload = {
        "schemaVersion": 1,
        "brainVersion": "v6.4 (OTA Live Brain)",
        "updatedDate": updated_date,
        "recommendedModels": {
            "groqPrimary": "openai/gpt-oss-20b",
            "openRouterDefault": "openrouter/free",
            "note": "Use Slot #7 Groq or Slot #5 OpenRouter for free daily quota.",
        },
        "pricingNote": "7-Day Free Trial, P200 Intro Pass, P100 Referral Bonus.",
        "announcementBuyer": f"Hub 50 MAX Rider Co-Pilot is now live! Live News updated: {short_ts}.",
        "announcementAdmin": f"Admin 49 Build Active. Live News updated: {short_ts}.",
        "latestFeatures": latest_features,
        "upcomingRoadmap": [
            "Hub 51: Shared Buyer + Admin Upgrade"
        ],
        "supportUrl": "https://m.me/digitalstorevalue",
    }

    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Updated max_brain_live.json (schemaVersion=1) at {short_ts}")


if __name__ == "__main__":
    main()

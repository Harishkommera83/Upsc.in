import asyncio
import datetime
import json
import os
import re
import urllib.request
from email.utils import parsedate_to_datetime
import feedparser
import edge_tts

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

FEEDS = [
    ("PIB (Govt of India)", "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"),
    ("PRS India (Parliament & Bills)", "https://prsindia.org/rss.xml"),
    ("AIR News (All India Radio)", "https://newsonair.gov.in/Nsd_RssFeed.aspx?cat=National"),
    ("RBI (Reserve Bank of India)", "https://www.rbi.org.in/pressreleases_rss.xml"),
    ("The Hindu (National)", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("The Hindu (Editorial)", "https://www.thehindu.com/opinion/editorial/feeder/default.rss"),
    ("Indian Express (Explained)", "https://indianexpress.com/section/explained/feed/"),
    ("Indian Express (India)", "https://indianexpress.com/section/india/feed/"),
]


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def is_english(text: str) -> bool:
    return not bool(re.search(r"[\u0900-\u097F]", text or ""))


def fetch_yesterday_news():
    now_ist = datetime.datetime.now(IST)
    yesterday_date = (now_ist - datetime.timedelta(days=1)).date()
    start_ist = datetime.datetime.combine(yesterday_date, datetime.time.min, tzinfo=IST)
    end_ist = datetime.datetime.combine(yesterday_date, datetime.time.max, tzinfo=IST)
    yest_label = yesterday_date.strftime("%-d %b %Y")
    today_label = now_ist.date().strftime("%-d %b %Y")

    exact_items = []
    recent_fallback = []
    seen = set()

    for source_name, url in FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:25]:
                title = (entry.get("title") or "").strip()
                link = (entry.get("link") or "").strip()
                if not title or not link or link in seen or not is_english(title):
                    continue
                seen.add(link)
                desc = clean_html(entry.get("summary") or entry.get("description") or "")[:320]
                pub_raw = entry.get("published") or entry.get("updated") or ""
                dt_ist = None
                if pub_raw:
                    try:
                        dt = parsedate_to_datetime(pub_raw)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=datetime.timezone.utc)
                        dt_ist = dt.astimezone(IST)
                    except Exception:
                        dt_ist = None

                item = {
                    "source": source_name,
                    "title": title,
                    "desc": desc,
                    "link": link,
                    "date": dt_ist.strftime("%-d %b %Y") if dt_ist else yest_label,
                    "ts": dt_ist.timestamp() if dt_ist else start_ist.timestamp(),
                }
                if dt_ist and start_ist <= dt_ist <= end_ist:
                    exact_items.append(item)
                elif dt_ist and (now_ist - dt_ist).total_seconds() <= 48 * 3600:
                    recent_fallback.append(item)
        except Exception:
            continue

    exact_items.sort(key=lambda x: x["ts"], reverse=True)
    recent_fallback.sort(key=lambda x: x["ts"], reverse=True)
    chosen = (exact_items if len(exact_items) >= 5 else exact_items + recent_fallback)[:10]
    return yesterday_date.isoformat(), yest_label, today_label, chosen


def call_gemini_script(yest_label: str, items: list) -> dict | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or not items:
        return None
    articles_text = "\n".join(
        f"{i+1}. [{it['date']}] ({it['source']}) {it['title']} — {it['desc']}"
        for i, it in enumerate(items)
    )
    prompt = (
        f"Prepare a comprehensive, minimum 15-minute UPSC CSE-level Daily Current Affairs Audio Briefing "
        f"covering 5 to 10 high-importance GS I-IV articles from {yest_label}.\n"
        f"LIVE NEWS FROM {yest_label} (12:00 AM to 11:59 PM IST):\n{articles_text}\n\n"
        f"RULES:\n"
        f"1. Write strictly in clear English.\n"
        f"2. Start spokenScript directly with the date and first topic (e.g., \"{yest_label}. Topic 1: ...\"). "
        f"DO NOT use filler greetings like 'Hello UPSC aspirants' or 'Welcome'.\n"
        f"3. Make spokenScript ~2,000-2,400 words (15+ minutes) explaining what happened, constitutional Articles/Acts/Committees, "
        f"concrete Mains examples, and Prelims takeaways, with no markdown symbols or URLs.\n"
        f"Return ONLY valid JSON: "
        f'{{"headline":"UPSC Daily News Radio","spokenScript":"...","sections":[{{"date":"{yest_label}","paper":"GS Paper II","title":"...","explanation":"...","linkage":"..."}}]}}'
    )

    for model in ("gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(txt)
        except Exception:
            continue
    return None


def build_fallback_script(yest_label: str, items: list) -> dict:
    parts = [
        f"Topic {i+1}, {it['date']}, from {it['source']}. {it['title']}. {it['desc']}"
        for i, it in enumerate(items)
    ]
    return {
        "headline": "UPSC Daily News Radio",
        "spokenScript": f"{yest_label}. " + " ".join(parts),
        "sections": [
            {
                "date": it["date"],
                "paper": it["source"],
                "title": it["title"],
                "explanation": it["desc"] or "Open the source link for full details.",
                "linkage": "Official Govt & Newspaper Feed (6 AM Auto-Build)",
            }
            for it in items
        ],
    }


async def synthesize_mp3(text: str, out_path: str):
    communicate = edge_tts.Communicate(text, voice="en-IN-NeerjaNeural", rate="-5%")
    await communicate.save(out_path)


def main():
    date_key, yest_label, today_label, items = fetch_yesterday_news()
    if not items:
        print("No items fetched; keeping existing radio.")
        return

    parsed = call_gemini_script(yest_label, items) or build_fallback_script(yest_label, items)
    sources = [{"title": f"{it['source']} ({it['date']})", "uri": it["link"]} for it in items]

    out_json = {
        "dateKey": date_key,
        "displayDate": yest_label,
        "builtOn": today_label,
        "audioUrl": "./daily_radio.mp3",
        "headline": parsed.get("headline", "UPSC Daily News Radio"),
        "spokenScript": parsed.get("spokenScript", ""),
        "sections": parsed.get("sections", []),
        "sources": sources,
    }

    asyncio.run(synthesize_mp3(out_json["spokenScript"], "daily_radio.mp3"))
    with open("daily_radio.json", "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)
    print(f"Built daily_radio.json & daily_radio.mp3 for {yest_label} ({len(items)} items)")


if __name__ == "__main__":
    main()

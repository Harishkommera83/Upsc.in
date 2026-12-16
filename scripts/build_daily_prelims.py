#!/usr/bin/env python3
"""
Builds daily_prelims.json at 6:00 AM IST via GitHub Actions.
Generates 20 UPSC CSE Prelims GS Paper I MCQs blending last-30-days
current affairs (PIB, PRS, AIR, RBI, The Hindu, Indian Express)
with static UPSC PYQ-style questions.
"""

import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import feedparser

IST = timezone(timedelta(hours=5, minutes=30))

RSS_FEEDS = [
    ("PIB", "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"),
    ("PRS India", "https://prsindia.org/rss.xml"),
    ("AIR News", "https://newsonair.gov.in/Nsd_RssFeed.aspx?cat=National"),
    ("RBI", "https://www.rbi.org.in/pressreleases_rss.xml"),
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("The Hindu Editorial", "https://www.thehindu.com/opinion/editorial/feeder/default.rss"),
    ("Indian Express Explained", "https://indianexpress.com/section/explained/feed/"),
    ("Indian Express", "https://indianexpress.com/section/india/feed/"),
]

STATIC_FALLBACK_BANK = [
    {
        "date": "Static / PYQ",
        "tag": "Polity · Constitutional Bodies",
        "q": "Consider the following statements regarding the Finance Commission of India:\n1. Its recommendations are advisory in nature and not legally binding on the Union Government.\n2. The Constitution specifies the exact qualifications of the Chairman and members of the Finance Commission.\nWhich of the statements given above is/are correct?",
        "options": ["A. 1 only", "B. 2 only", "C. Both 1 and 2", "D. Neither 1 nor 2"],
        "answerIndex": 0,
        "explanation": "Statement 1 is correct: Finance Commission recommendations are advisory. Statement 2 is incorrect: Article 280(2) empowers Parliament by law to determine the qualifications of members and the manner of their selection (Finance Commission Act, 1951)."
    },
    {
        "date": "Static / PYQ",
        "tag": "Polity · Parliament",
        "q": "With reference to Money Bills under the Constitution of India, consider the following statements:\n1. A Money Bill can be introduced in either House of Parliament with the prior recommendation of the President.\n2. The Rajya Sabha cannot amend or reject a Money Bill, and must return it within 14 days.\n3. The decision of the Speaker of the Lok Sabha on whether a Bill is a Money Bill is final.\nHow many of the above statements are correct?",
        "options": ["A. Only one", "B. Only two", "C. All three", "D. None"],
        "answerIndex": 1,
        "explanation": "Statement 1 is incorrect: A Money Bill can only be introduced in the Lok Sabha (Article 109). Statements 2 and 3 are correct under Articles 109 and 110(3)."
    },
    {
        "date": "Static / PYQ",
        "tag": "Economy · Monetary Policy",
        "q": "If the Reserve Bank of India decides to adopt an expansionist monetary policy, which of the following would it NOT do?\n1. Cut and optimize the Statutory Liquidity Ratio (SLR)\n2. Increase the Marginal Standing Facility (MSF) Rate\n3. Cut the Bank Rate and Repo Rate\nSelect the correct answer using the code given below:",
        "options": ["A. 1 and 2 only", "B. 2 only", "C. 1 and 3 only", "D. 1, 2 and 3"],
        "answerIndex": 1,
        "explanation": "Increasing the MSF rate tightens liquidity (contractionary), whereas cutting SLR, Bank Rate, and Repo Rate injects liquidity (expansionary)."
    },
    {
        "date": "Static / PYQ",
        "tag": "Environment · Protected Areas",
        "q": "Consider the following pairs of Ramsar Sites and their respective States:\n1. Chilika Lake : Odisha\n2. Keoladeo National Park : Rajasthan\n3. Loktak Lake : Manipur\n4. Deepor Beel : Tripura\nHow many of the above pairs are correctly matched?",
        "options": ["A. Only one pair", "B. Only two pairs", "C. Only three pairs", "D. All four pairs"],
        "answerIndex": 2,
        "explanation": "Pairs 1, 2, and 3 are correctly matched. Pair 4 is incorrect: Deepor Beel is located in Assam, not Tripura."
    },
    {
        "date": "Static / PYQ",
        "tag": "Modern History · National Movement",
        "q": "With reference to the Swadeshi Movement, consider the following statements:\n1. It contributed to the revival of indigenous artisan crafts and industries.\n2. The National Council of Education was established as a part of the Swadeshi Movement.\nWhich of the statements given above is/are correct?",
        "options": ["A. 1 only", "B. 2 only", "C. Both 1 and 2", "D. Neither 1 nor 2"],
        "answerIndex": 2,
        "explanation": "Both statements are correct. The Swadeshi Movement (1905) spurred indigenous enterprises (like Bengal Chemicals) and led to the National Council of Education (1906)."
    },
    {
        "date": "Static / PYQ",
        "tag": "Geography · Indian Rivers",
        "q": "Consider the following tributaries:\n1. Kabini\n2. Bhavani\n3. Hemavati\n4. Sabari\nHow many of the above are tributaries of the Kaveri River?",
        "options": ["A. Only one", "B. Only two", "C. Only three", "D. All four"],
        "answerIndex": 2,
        "explanation": "Kabini, Bhavani, and Hemavati are tributaries of the Kaveri. Sabari is a major tributary of the Godavari River."
    },
    {
        "date": "Static / PYQ",
        "tag": "Polity · Fundamental Rights",
        "q": "Statement-I: Under Article 32, the Supreme Court can issue writs only for the enforcement of Fundamental Rights.\nStatement-II: The writ jurisdiction of High Courts under Article 226 is narrower than that of the Supreme Court under Article 32.\nWhich one of the following is correct in respect of the above statements?",
        "options": [
            "A. Both Statement-I and Statement-II are correct and Statement-II explains Statement-I",
            "B. Both Statement-I and Statement-II are correct but Statement-II does not explain Statement-I",
            "C. Statement-I is correct but Statement-II is incorrect",
            "D. Statement-I is incorrect but Statement-II is correct"
        ],
        "answerIndex": 2,
        "explanation": "Statement-I is correct. Statement-II is incorrect: High Courts under Article 226 have wider writ jurisdiction because they can issue writs for both Fundamental Rights and other legal rights."
    },
    {
        "date": "Static / PYQ",
        "tag": "Economy · External Sector",
        "q": "With reference to Balance of Payments (BoP), which of the following constitute the Current Account?\n1. Balance of trade in goods\n2. Balance of invisibles (services, remittances)\n3. Foreign Direct Investment (FDI)\n4. Special Drawing Rights (SDRs)\nSelect the correct answer using the code given below:",
        "options": ["A. 1 and 2 only", "B. 1, 2 and 3 only", "C. 2 and 4 only", "D. 1, 2, 3 and 4"],
        "answerIndex": 0,
        "explanation": "Trade in goods and invisibles (services, transfers, income) form the Current Account. FDI and portfolio investments are part of the Capital Account."
    },
    {
        "date": "Static / PYQ",
        "tag": "Science & Tech · Space",
        "q": "With reference to Lagrange Points in space missions, consider the following statements:\n1. At a Lagrange Point, the gravitational pull of two large bodies equals the centripetal force required for a small object to move with them.\n2. The L1 point of the Sun-Earth system allows uninterrupted observation of the Sun without occultation or eclipses.\nWhich of the statements given above is/are correct?",
        "options": ["A. 1 only", "B. 2 only", "C. Both 1 and 2", "D. Neither 1 nor 2"],
        "answerIndex": 2,
        "explanation": "Both statements are correct. Aditya-L1 is placed in a halo orbit around the Sun-Earth L1 point for continuous solar observation."
    },
    {
        "date": "Static / PYQ",
        "tag": "Environment · Legislation",
        "q": "Under the Wildlife (Protection) Act, 1972 (as amended), which of the following authorities has the power to notify a Tiger Reserve?",
        "options": [
            "A. Union Ministry of Environment, Forest and Climate Change unilaterally",
            "B. State Government on the recommendation of the National Tiger Conservation Authority (NTCA)",
            "C. National Board for Wildlife directly",
            "D. Central Zoo Authority in consultation with the State Forest Department"
        ],
        "answerIndex": 1,
        "explanation": "Under Section 38V of the Wildlife (Protection) Act, 1972, the State Government notifies an area as a Tiger Reserve on the recommendation of the NTCA."
    },
]


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def is_english(text: str) -> bool:
    return not bool(re.search(r"[\u0900-\u097F]", text or ""))


def parse_entry_ist(entry) -> datetime | None:
    raw = entry.get("published") or entry.get("updated") or ""
    if raw:
        try:
            dt = parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(IST)
        except Exception:
            pass
    for key in ("published_parsed", "updated_parsed"):
        st = entry.get(key)
        if st:
            try:
                ts = time.mktime(st)
                return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(IST)
            except Exception:
                pass
    return None


def fetch_last_30_days_news():
    now_ist = datetime.now(IST)
    cutoff = now_ist - timedelta(days=30)
    today_label = now_ist.strftime("%d %b %Y")
    ago_label = cutoff.strftime("%d %b %Y")
    date_key = now_ist.strftime("%Y-%m-%d")

    items = []
    seen_titles = set()

    for source_name, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 UPSC-Prelims-Builder/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw_xml = resp.read()
            feed = feedparser.parse(raw_xml)
            for entry in feed.entries[:25]:
                title = clean_html(entry.get("title", ""))
                desc = clean_html(entry.get("summary", "") or entry.get("description", ""))
                link = entry.get("link", "")
                if not title or not is_english(title + " " + desc):
                    continue
                dt_ist = parse_entry_ist(entry)
                if dt_ist and dt_ist < cutoff:
                    continue
                norm = re.sub(r"\W+", "", title.lower())[:50]
                if norm in seen_titles:
                    continue
                seen_titles.add(norm)
                items.append({
                    "source": source_name,
                    "title": title,
                    "desc": desc[:320],
                    "link": link,
                    "date": (dt_ist or now_ist).strftime("%d %b %Y"),
                })
        except Exception as e:
            print(f"Feed warning ({source_name}): {e}")

    return date_key, today_label, f"{ago_label} – {today_label}", items[:35]


def call_gemini_prelims(today_label: str, range_label: str, items: list[dict]) -> list[dict] | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    articles_text = "\n".join(
        f"[{i+1}] ({it['date']}) {it['source']}: {it['title']} — {it['desc']}"
        for i, it in enumerate(items[:28])
    )

    prompt = f"""Generate a 20-question UPSC CSE Prelims GS Paper I mock set blending current affairs from {range_label} with static UPSC PYQ-style questions.

CRITICAL RULES:
1. Exactly 20 questions covering 20 DISTINCT topics across Polity, Economy, Environment & Ecology, Geography, History/Culture, Science & Tech, and International Relations (zero topic repetition).
2. Use authentic UPSC Prelims formats: multi-statement ("1 and 2 only"), Statement-I/Statement-II, and "How many of the above pairs/statements..." elimination.
3. NEVER mention specific news dates or source names (like "PIB", "The Hindu", "recently in December") inside the question stem ("q"). Put the news date (or "Static / PYQ") ONLY in the "date" metadata field.
4. Keep all 4 options plausible and concise, with clear, exam-oriented explanations.

LIVE NEWS CONTEXT ({range_label}):
{articles_text}

Return ONLY a valid JSON array of 20 objects:
[
  {{
    "date": "{today_label}",
    "tag": "Polity · Current Affairs",
    "q": "Consider the following statements...",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answerIndex": 0,
    "explanation": "..."
  }}
]"""

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4},
    }).encode("utf-8")

    for model in ("gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            match = re.search(r"\[[\s\S]*\]", text)
            if match:
                arr = json.loads(match.group(0))
                if isinstance(arr, list) and len(arr) >= 15:
                    return arr[:20]
        except Exception as e:
            print(f"Gemini prelims warning ({model}): {e}")
    return None


def build_fallback_prelims(today_label: str, items: list[dict]) -> list[dict]:
    questions = []
    # Mix up to 10 current-affairs concept MCQs from RSS + 10 static PYQ MCQs = 20
    for it in items[:10]:
        questions.append({
            "date": it["date"],
            "tag": f"Current Affairs · {it['source']}",
            "q": f"With reference to recent policy and governance developments:\n\"{it['title']}\"\nWhich of the following best describes the core context of this development?",
            "options": [
                f"A. {it['desc'][:140]}" if it["desc"] else f"A. Initiative linked to {it['title'][:90]}",
                "B. A constitutional amendment bill passed under Article 368",
                "C. A bilateral defence logistics agreement outside India",
                "D. None of the above",
            ],
            "answerIndex": 0,
            "explanation": f"Source ({it['source']}, {it['date']}): {it['desc'] or it['title']}",
        })
    idx = 0
    while len(questions) < 20:
        questions.append(STATIC_FALLBACK_BANK[idx % len(STATIC_FALLBACK_BANK)])
        idx += 1
    return questions[:20]


def main():
    date_key, today_label, range_label, items = fetch_last_30_days_news()
    questions = call_gemini_prelims(today_label, range_label, items) or build_fallback_prelims(today_label, items)
    sources = [{"title": f"{it['source']} ({it['date']})", "uri": it["link"]} for it in items[:15]]

    out_json = {
        "dateKey": date_key,
        "displayDate": today_label,
        "rangeLabel": range_label,
        "builtOn": today_label,
        "theme": "Daily 6 AM Mixed GS + Current Affairs",
        "questions": questions,
        "sources": sources,
    }

    with open("daily_prelims.json", "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)
    print(f"Built daily_prelims.json for {today_label} ({len(questions)} questions)")


if __name__ == "__main__":
    main()

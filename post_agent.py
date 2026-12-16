"""Daily LinkedIn post agent — digital marketing edition, free images.

What it does, every run:
  1. Picks today's topic from a rotating digital-marketing list
     (Google Ads, SEO, AEO, GEO, Meta Ads, LinkedIn Ads, analytics,
     product marketing, websites/CRO, and the other ad platforms).
  2. Writes a short, practical post about that topic with Gemini
     (gemini-3.5-flash-lite — gemini-2.5-flash was retired for new
     users, 404 on 11 Dec 2026). Text generation uses the free
     Gemini tier already in use.
  3. Builds the post image from a REAL stock photo — Option 1,
     chosen 11 Dec 2026, varied 14 Dec 2026 after Abdullah said the
     images looked identical. No AI-generated illustration, so
     nothing looks AI-generated. Keywords are taken from today's
     post copy plus the topic, then openly licensed photos are
     searched on Openverse (free, no API key). Google Images is NOT used: images there are mostly
     copyrighted, and reposting them on a mature LinkedIn profile
     risks copyright takedowns. A large candidate pool is collected
     and the photo is chosen by a hash of the date and post text,
     so different posts get different photos instead of always the
     first search result. The photo is cropped to 1200x627 with a
     small headline panel (accent colour varies by post). No paid
     image model, no extra API key, no per-image cost. The image
     shows only the topic headline and subtitle — no author name,
     no "Digital Marketing" / "Daily Insight" labels. If no photo
     is found or the download fails, it falls back to a clean
     minimal text card built locally with Pillow. If the image step
     fails entirely, the script still publishes the text-only post.
  4. Uploads the image to LinkedIn (registerUpload -> PUT -> ugcPosts
     with shareMediaCategory IMAGE) and publishes the post.

Secrets (GitHub repo Settings > Secrets and variables > Actions):
  GEMINI_API_KEY, LINKEDIN_ACCESS_TOKEN (scopes: openid, profile,
  w_member_social; the token also supplies the person ID, so no
  hard-coded LinkedIn person ID is needed).
"""

import datetime
import hashlib
import io
import re
import os
import textwrap

import requests


GEMINI_KEY = os.environ["GEMINI_API_KEY"].strip()
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"].strip()

TEXT_MODEL = "gemini-3.5-flash-lite"

# Rotating topics — one per day, in order, so the feed covers the
# whole digital-marketing domain instead of repeating one theme.
TOPICS = [
    "Google Ads — search campaigns, bidding and Quality Score",
    "SEO — technical SEO, on-page optimisation and search rankings",
    "AEO — answer engine optimisation for AI answers and voice search",
    "GEO — generative engine optimisation, getting cited by AI search",
    "Meta Ads — Facebook and Instagram advertising and creative testing",
    "LinkedIn Ads — B2B targeting, lead generation and ABM",
    "TikTok Ads — short-form video ads and Spark Ads",
    "Microsoft Ads — Bing Ads and search advertising beyond Google",
    "Google Analytics 4 — GA4 reporting, events and attribution",
    "Google Search Console — indexing, queries and fixing visibility drops",
    "Website CRO — landing pages, conversion rate optimisation and A/B testing",
    "Product marketing — positioning, messaging and go-to-market",
    "Marketing analytics — dashboards, UTM tracking and measuring ROI",
    "Email marketing and marketing automation — HubSpot, nurture and retention",
]

today = datetime.date.today()
# Skip 11 Dec 2026 only, as requested by Abdullah on 11 Dec 2026:
# several manual test posts already went out that day, so the
# scheduled 09:00 PKT run that day must not post again. This check
# does nothing on any other date, so normal daily posting resumes
# on 12 Dec 2026 automatically — no need to undo it.
if today == datetime.date(2026, 12, 11):
    print("Skipping today's run (11 Dec 2026) as requested — no post published.")
    raise SystemExit(0)

# Skip 14 Dec 2026 scheduled run, as requested by Abdullah on
# 14 Dec 2026: he already ran the workflow manually that morning
# and it published with the fixed designed graphic, so a delayed
# scheduled 09:00 PKT run landing later that day must not post a
# duplicate. Normal daily posting resumes 15 Dec automatically.
if today == datetime.date(2026, 12, 14) and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
    print("Skipping 14 Dec 2026 scheduled run — already posted manually today, no duplicate.")
    raise SystemExit(0)

# Very late scheduled runs skip instead of posting a duplicate.
# GitHub often delays the 04:00 UTC (09:00 PKT) schedule by hours.
# Abdullah authorised on 14 Dec 2026 a daily 11:00 PKT check that
# triggers the workflow manually if it has not run by then, so a
# scheduled run arriving after 06:00 UTC (11:00 PKT) must not post
# a second time. Manual (workflow_dispatch) runs always proceed.
if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    if now_utc.hour >= 6:
        print(
            f"Skipping very late scheduled run at {now_utc:%H:%M} UTC — "
            "the 11:00 PKT check handles today's post, no duplicate."
        )
        raise SystemExit(0)

TOPIC = TOPICS[today.toordinal() % len(TOPICS)]


# No need to paste your LinkedIn person ID here any more.
# It is fetched automatically from LinkedIn using the access
# token already stored as a GitHub secret, so the public
# profile URL slug (abdullah-rafaqat-...) is NOT the ID.
def get_person_id():
    headers = {
        "Authorization": f"Bearer {LINKEDIN_TOKEN}",
        "LinkedIn-Version": "202601",
    }
    me_res = requests.get(
        "https://api.linkedin.com/v2/me", headers=headers, timeout=30
    )
    if me_res.status_code == 200 and me_res.json().get("id"):
        return me_res.json()["id"]
    userinfo_res = requests.get(
        "https://api.linkedin.com/v2/userinfo", headers=headers, timeout=30
    )
    if userinfo_res.status_code == 200 and userinfo_res.json().get("sub"):
        return userinfo_res.json()["sub"]
    raise RuntimeError(
        "Could not get LinkedIn person ID. "
        f"/v2/me returned {me_res.status_code}: {me_res.text} "
        f"/v2/userinfo returned {userinfo_res.status_code}: {userinfo_res.text}"
    )


PERSON_ID = get_person_id()
user_urn = f"urn:li:person:{PERSON_ID}"
print(f"Today's topic: {TOPIC}")


# 1. Generate the post text using Gemini
# (was "https://googleapis.com" — no model, no generateContent path.)

prompt = (
    f"Write a complete LinkedIn post of 90 to 130 words sharing a practical, "
    f"specific tip about this digital marketing topic: {TOPIC}. "
    f"Give one concrete example or a number a marketer can actually use — not generic "
    f"advice. Use a natural, conversational tone, as if an experienced digital marketer "
    f"is sharing what actually worked for them. Do not use hashtags, emojis, or robotic "
    f"buzzwords. Start with a strong hook line. The post must be complete: finish every "
    f"sentence, end with a full concluding sentence, and never stop mid-sentence."
)

gemini_url = (
    "https://generativelanguage.googleapis.com/v1beta/"
    f"models/{TEXT_MODEL}:generateContent"
)

def _generate_post_text():
    res = requests.post(
        gemini_url,
        params={"key": GEMINI_KEY},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 2048, "temperature": 0.8},
        },
        timeout=60,
    )
    if res.status_code != 200:
        raise RuntimeError(f"Gemini API failed ({res.status_code}): {res.text}")
    try:
        candidate = res.json()["candidates"][0]
        text = candidate["content"]["parts"][0]["text"].strip()
        finish = candidate.get("finishReason", "")
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Gemini returned an unexpected response: {res.text}") from exc
    return text, finish


def _complete_post(text):
    """True only for a full caption: enough words, ends a sentence."""
    return len(text.split()) >= 60 and text.rstrip().endswith((".", "!", "?"))


post_text, finish_reason = _generate_post_text()
if finish_reason == "MAX_TOKENS" or not _complete_post(post_text):
    print(f"Caption looked incomplete (finish={finish_reason}); regenerating once.")
    post_text, finish_reason = _generate_post_text()

if not _complete_post(post_text):
    # Never publish a caption that stops mid-sentence: keep whole
    # sentences only, and fail loudly if too little survives.
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", post_text) if s.strip()]
    whole = [s for s in sentences if s.endswith((".", "!", "?"))]
    post_text = " ".join(whole)
    if len(post_text.split()) < 40:
        raise RuntimeError("Gemini returned an incomplete caption twice; not posting.")

if not post_text:
    raise RuntimeError("Gemini returned an empty post.")

print("Generated post successfully.")
print(post_text)
print("---")


# 2. Build the image from a REAL stock photo (Option 1).
# Returns (image_bytes, mime_type) or (None, None) on any failure —
# a failed image must never kill the daily post.
# Photo queries, one per topic — chosen so the photo matches the
# day's topic instead of being a generic image.
# Several different photo searches per topic, so the same topic does
# not always return the same first photo. Keywords from the post copy
# are added on top of these at runtime.
PHOTO_QUERIES = {
    "Google Ads": ["online advertising", "laptop office", "digital marketing", "computer advertising"],
    "SEO": ["analytics charts", "laptop office", "search engine", "website laptop"],
    "AEO": ["smart speaker", "voice assistant", "smartphone person", "home technology"],
    "GEO": ["artificial intelligence", "laptop office", "computer technology", "chatbot screen"],
    "Meta Ads": ["smartphone person", "social media", "mobile phone", "person cafe phone"],
    "LinkedIn Ads": ["business meeting", "professional networking", "office team", "business people"],
    "TikTok Ads": ["video filming", "smartphone camera", "content creator", "recording video"],
    "Microsoft Ads": ["laptop office", "person laptop", "business computer", "office worker"],
    "Google Analytics 4": ["analytics charts", "data dashboard", "computer graphs", "laptop charts"],
    "Google Search Console": ["website laptop", "analytics charts", "laptop office", "computer screen"],
    "Website CRO": ["website design", "online shopping", "laptop website", "ecommerce computer"],
    "Product marketing": ["marketing team", "business presentation", "team meeting", "office brainstorming"],
    "Marketing analytics": ["analytics charts", "data dashboard", "business meeting", "computer graphs"],
    "Email marketing and marketing automation": ["email laptop", "laptop office", "smartphone email", "person computer"],
}

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "you",
    "are", "was", "were", "will", "can", "not", "but", "have", "has",
    "one", "two", "all", "more", "most", "than", "then", "when", "what",
    "how", "why", "who", "into", "over", "under", "about", "after",
    "before", "every", "each", "just", "only", "very", "much", "many",
    "get", "got", "make", "made", "use", "using", "used", "way", "ways",
    "day", "days", "week", "time", "work", "works", "working", "good",
    "best", "better", "first", "last", "new", "same", "other", "people",
}


def _post_keywords(post_text, limit=4):
    """Popular keywords from the post copy, most frequent first."""
    words = re.findall(r"[a-z][a-z\-]{3,}", (post_text or "").lower())
    counts = {}
    for word in words:
        if word not in _STOPWORDS:
            counts[word] = counts.get(word, 0) + 1
    ranked = sorted(counts, key=lambda w: (-counts[w], w))
    return ranked[:limit]


def _load_pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont

        return Image, ImageDraw, ImageFont
    except Exception:
        # Pillow is free and open source. The workflow file cannot be
        # updated by this GitHub App (403, no workflow permission), so
        # install it at runtime if the runner does not have it yet.
        import subprocess
        import sys

        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--quiet", "Pillow"]
        )
        from PIL import Image, ImageDraw, ImageFont

        return Image, ImageDraw, ImageFont


def _font(ImageFont, bold, size):
    for path in (
        f"/usr/share/fonts/truetype/dejavu/DejaVuSans-{'Bold' if bold else ''}.ttf",
        f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'Bold' if bold else ''}.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


_ACCENTS = [(245, 158, 11), (20, 184, 166), (56, 189, 248), (244, 114, 182), (163, 230, 53)]


def _overlay_text(img, headline, subtitle, seed=""):
    """Small headline panel bottom-left, so the photo itself shows.

    The accent colour varies by post, so consecutive images do not
    all look identical.
    """
    from PIL import ImageDraw, ImageFont

    accent = _ACCENTS[int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(_ACCENTS)]
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rectangle([0, 627 - 190, 1200, 627], fill=(8, 20, 38, 168))
    draw.rectangle([64, 627 - 158, 64 + 72, 627 - 148], fill=accent)
    title_font = _font(ImageFont, True, 64)
    sub_font = _font(ImageFont, False, 29)
    draw.text((64, 627 - 132), headline, font=title_font, fill=(255, 255, 255))
    lines = textwrap.wrap(subtitle, width=62)[:1]
    if lines:
        draw.text((64, 627 - 52), lines[0], font=sub_font, fill=(225, 238, 240))
    return img


def _minimal_card(topic):
    """Fallback: clean minimal text card (Option 2 style), no photo."""
    Image, ImageDraw, ImageFont = _load_pillow()
    width, height = 1200, 627
    headline, _, subtitle = topic.partition(" — ")
    img = Image.new("RGB", (width, height), (11, 31, 58))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / height
        colour = (int(11 + 3 * t), int(31 + 63 * t), int(58 + 36 * t))
        draw.line([(0, y), (width, y)], fill=colour)
    draw.rectangle([80, 110, 150, 120], fill=(245, 158, 11))
    title_font = _font(ImageFont, True, 96)
    sub_font = _font(ImageFont, False, 36)
    draw.text((80, 160), headline.strip(), font=title_font, fill=(255, 255, 255))
    y = 300
    for line in textwrap.wrap(subtitle.strip(), width=48)[:2]:
        draw.text((80, y), line, font=sub_font, fill=(200, 230, 230))
        y += 48
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), "image/png"


def _openverse_candidates(query):
    """Openly licensed photo candidates from Openverse (free, no key)."""
    out = []
    try:
        # Curated stock libraries only (StockSnap + Rawpixel, CC0).
        # General Flickr uploads produced irrelevant images (e.g. a
        # pink van for Microsoft Ads, 14 Dec 2026) that look bad on a
        # mature profile, so they are excluded entirely.
        results = []
        for source in ("stocksnap", "rawpixel"):
            search = requests.get(
                "https://api.openverse.org/v1/images/",
                params={
                    "q": query, "license_type": "commercial",
                    "page_size": 20, "source": source,
                },
                timeout=30,
            )
            if search.status_code == 200:
                results.extend(search.json().get("results", []))
        if results:
            relevant = {
                "laptop", "computer", "office", "business", "person", "people",
                "man", "woman", "meeting", "team", "work", "working", "screen",
                "phone", "smartphone", "mobile", "data", "chart", "graph",
                "marketing", "professional", "desk", "technology", "internet",
                "website", "analytics", "presentation", "coworking",
            }
            irrelevant = {
                "flip-flop", "flipflop", "shoe", "shoes", "drawing", "sketch",
                "cartoon", "toy", "game", "games", "console", "doodle",
                "illustration", "painting", "animal", "dog", "cat", "food",
                "screenshot", "diagram", "infographic", "slide", "slides",
            }
            for result in results:
                url = result.get("url")
                tags = {(t.get("name") or "").lower() for t in (result.get("tags") or [])}
                if tags & irrelevant:
                    continue
                if tags and not (tags & relevant):
                    continue
                if url and (result.get("width") or 0) >= 900:
                    out.append({
                        "url": url,
                        "credit": f"{result.get('creator', 'unknown')} "
                                  f"({result.get('license', 'unknown')}) — "
                                  f"{result.get('foreign_landing_url', '')}",
                    })
    except Exception as exc:  # noqa: BLE001
        print(f"Openverse search failed for {query!r}: {exc}")
    return out



def _pexels_candidates(query):
    """High-quality licensed photos from Pexels, if a free API key is set.

    Abdullah can add PEXELS_API_KEY as a GitHub secret (free key from
    pexels.com/api). Pexels photos are free to use commercially, unlike
    Google Images results. Without the key this returns nothing and
    Openverse is used instead.
    """
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key:
        return []
    out = []
    try:
        search = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "per_page": 20, "orientation": "landscape"},
            headers={"Authorization": key},
            timeout=30,
        )
        if search.status_code == 200:
            for photo in search.json().get("photos", []):
                src = photo.get("src") or {}
                url = src.get("large2x") or src.get("large") or src.get("original")
                if url and (photo.get("width") or 0) >= 900:
                    out.append({
                        "url": url,
                        "credit": f"{photo.get('photographer', 'unknown')} via Pexels — {photo.get('url', '')}",
                    })
    except Exception as exc:  # noqa: BLE001
        print(f"Pexels search failed for {query!r}: {exc}")
    return out



# --- Designed graphics (chosen 14 Dec 2026) ---
# Original artwork built from the post theme: no stock photo, no
# copied image, relevant to the copy every time. Layout is fixed:
# text column on the left (max 540px wide), visual card on the
# right, so elements never overlap or cut the text.
_TOPIC_STYLE = {
    "Google Ads": ((8, 47, 73), (14, 116, 144), (125, 211, 252), "search"),
    "SEO": ((20, 83, 45), (21, 128, 61), (134, 239, 172), "ranking"),
    "AEO": ((76, 29, 149), (124, 58, 237), (196, 181, 253), "voice"),
    "GEO": ((30, 27, 75), (67, 56, 202), (165, 180, 252), "chat"),
    "Meta Ads": ((12, 74, 110), (2, 132, 199), (125, 211, 252), "phone"),
    "LinkedIn Ads": ((12, 45, 92), (10, 102, 194), (147, 197, 253), "targeting"),
    "TikTok Ads": ((17, 24, 39), (55, 65, 81), (249, 168, 212), "video"),
    "Microsoft Ads": ((8, 47, 73), (14, 116, 144), (125, 211, 252), "targeting"),
    "Google Analytics 4": ((17, 24, 39), (30, 58, 138), (147, 197, 253), "chart"),
    "Google Search Console": ((19, 78, 74), (13, 148, 136), (153, 246, 228), "chart"),
    "Website CRO": ((124, 45, 18), (234, 88, 12), (253, 186, 116), "funnel"),
    "Product marketing": ((88, 28, 135), (147, 51, 234), (216, 180, 254), "launch"),
    "Marketing analytics": ((17, 24, 39), (30, 58, 138), (147, 197, 253), "chart"),
    "Email marketing and marketing automation": ((80, 7, 36), (190, 24, 93), (249, 168, 212), "inbox"),
}


def _wrap_to_width(draw, text, font, max_width, max_lines):
    words = text.split()
    lines, line = [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
            if len(lines) >= max_lines:
                break
    if line and len(lines) < max_lines:
        lines.append(line)
    return lines[:max_lines]


def _fit_font(draw, text, bold, start_size, max_width, max_lines):
    from PIL import ImageFont

    size = start_size
    while size > 30:
        font = _font(ImageFont, bold, size)
        lines = _wrap_to_width(draw, text, font, max_width, max_lines + 2)
        if len(lines) <= max_lines:
            return font, lines
        size -= 4
    font = _font(ImageFont, bold, size)
    return font, _wrap_to_width(draw, text, font, max_width, max_lines)


def _designed_graphic(topic, post_text=""):
    from PIL import Image, ImageDraw, ImageFont

    headline_topic, _, subtitle = topic.partition(" — ")
    headline_topic = headline_topic.strip()
    subtitle = subtitle.strip()
    top, bottom, accent, visual = _TOPIC_STYLE.get(
        headline_topic, ((17, 24, 39), (30, 58, 138), (147, 197, 253), "chart")
    )

    # Minimal text on the image (Abdullah, 16 Dec 2026): heavy text
    # duplicates the caption and limits reach. Only the topic heading,
    # the visual infographic, and the subtitle line at the bottom.

    img = Image.new("RGB", (1200, 627), top)
    draw = ImageDraw.Draw(img, "RGBA")
    for y in range(627):
        t = y / 627
        draw.line([(0, y), (1200, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    for x, y, r in [(1080, 60, 200), (1140, 540, 150), (60, 580, 110)]:
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 22))

    # Left column: big topic heading only, subtitle at the bottom.
    draw.rectangle([64, 196, 136, 206], fill=accent)
    head_font, head_lines = _fit_font(draw, headline_topic, True, 84, 520, 3)
    y = 228
    for line in head_lines:
        draw.text((64, y), line, font=head_font, fill=(255, 255, 255))
        y += int(head_font.size * 1.15)
    draw.rectangle([64, 518, 136, 526], fill=accent)
    sub_font, sub_lines = _fit_font(draw, subtitle, False, 30, 520, 2)
    y = 540
    for line in sub_lines:
        draw.text((64, y), line, font=sub_font, fill=(226, 238, 245))
        y += int(sub_font.size * 1.25)

    # Right visual card: x 650..1136.
    draw.rounded_rectangle([650, 88, 1136, 539], radius=26, fill=(255, 255, 255, 246))
    ink, grey = (15, 23, 42), (100, 116, 139)
    if visual == "chart":
        draw.text((690, 118), "Performance", font=_font(ImageFont, True, 29), fill=ink)
        vals = [45, 70, 55, 95, 130, 175]
        cols = [(59, 130, 246), (245, 158, 11), (20, 184, 166), (236, 72, 153), (99, 102, 241), (34, 197, 94)]
        for i, v in enumerate(vals):
            x = 700 + i * 68
            draw.rounded_rectangle([x, 455 - v, x + 42, 455], radius=8, fill=cols[i])
        draw.line([(690, 455), (1100, 455)], fill=(148, 163, 184), width=3)
        draw.text((690, 475), "Growth that compounds", font=_font(ImageFont, True, 28), fill=(22, 163, 74))
    elif visual == "ranking":
        draw.text((690, 118), "Search ranking", font=_font(ImageFont, True, 29), fill=ink)
        rows = [("#1", "Your guide", True), ("#2", "Competitor A", False), ("#3", "Competitor B", False), ("#4", "Directory listing", False)]
        for i, (rank, label, first) in enumerate(rows):
            yy = 175 + i * 82
            draw.rounded_rectangle([690, yy, 1096, yy + 60], radius=14,
                                   fill=(240, 253, 244) if first else (248, 250, 252),
                                   outline=(34, 197, 94) if first else (226, 232, 240), width=3)
            draw.text((712, yy + 14), rank, font=_font(ImageFont, True, 28), fill=(22, 163, 74) if first else (71, 85, 105))
            draw.text((790, yy + 16), label, font=_font(ImageFont, False, 27), fill=ink)
    elif visual in ("targeting", "search"):
        draw.text((690, 118), "Audience targeting", font=_font(ImageFont, True, 29), fill=ink)
        draw.rounded_rectangle([690, 165, 1096, 225], radius=30, outline=(148, 163, 184), width=3)
        draw.text((720, 180), "B2B software", font=_font(ImageFont, False, 28), fill=(51, 65, 85))
        rows = [("Job title", "Marketing Director"), ("Company size", "51–200"), ("Industry", "SaaS / B2B")]
        cols = [(14, 116, 144), (245, 158, 11), (20, 184, 166)]
        for i, (label, val) in enumerate(rows):
            yy = 260 + i * 82
            draw.ellipse([695, yy + 6, 725, yy + 36], fill=cols[i])
            draw.text((745, yy), label, font=_font(ImageFont, True, 27), fill=ink)
            draw.text((745, yy + 34), val, font=_font(ImageFont, False, 25), fill=grey)
    elif visual == "funnel":
        draw.text((690, 118), "Conversion funnel", font=_font(ImageFont, True, 29), fill=ink)
        rows = [("Visitors", "10,000", 380), ("Leads", "1,240", 300), ("Customers", "186", 210)]
        cols = [(59, 130, 246), (245, 158, 11), (34, 197, 94)]
        for i, (label, val, w) in enumerate(rows):
            yy = 190 + i * 105
            x = 893 - w // 2
            draw.rounded_rectangle([x, yy, x + w, yy + 72], radius=16, fill=cols[i])
            draw.text((893 - draw.textlength(label, font=_font(ImageFont, True, 27)) / 2, yy + 8), label, font=_font(ImageFont, True, 27), fill=(255, 255, 255))
            draw.text((893 - draw.textlength(val, font=_font(ImageFont, False, 24)) / 2, yy + 40), val, font=_font(ImageFont, False, 24), fill=(255, 255, 255))
    elif visual in ("phone", "video", "inbox", "voice", "chat", "launch"):
        labels = {
            "phone": ("Social feed", ["Sponsored post", "Engaged audience", "Leads, not likes"]),
            "video": ("Short-form video", ["Hook in 2 seconds", "Spark the winners", "Watch time wins"]),
            "inbox": ("Email automation", ["Welcome flow", "Abandoned cart", "Win-back campaign"]),
            "voice": ("Voice answers", ["Ask a question", "Get one answer", "Be that answer"]),
            "chat": ("AI search", ["User asks AI", "AI cites sources", "Be cited"]),
            "launch": ("Product launch", ["Positioning first", "Proof over features", "Launch, then learn"]),
        }
        title, rows = labels[visual]
        draw.text((690, 118), title, font=_font(ImageFont, True, 29), fill=ink)
        cols = [(59, 130, 246), (245, 158, 11), (20, 184, 166)]
        for i, label in enumerate(rows):
            yy = 190 + i * 105
            draw.rounded_rectangle([690, yy, 1096, yy + 78], radius=16, fill=(248, 250, 252), outline=(226, 232, 240), width=2)
            draw.ellipse([715, yy + 24, 745, yy + 54], fill=cols[i])
            draw.text((765, yy + 24), label, font=_font(ImageFont, False, 28), fill=ink)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue(), "image/jpeg"


def generate_image(topic, post_text=""):
    # Designed graphic first (chosen 14 Dec 2026): original, relevant
    # to the post theme, no stock-photo lottery.
    # IMPORTANT: Pillow must be loaded/installed BEFORE this — in
    # GitHub Actions it is not preinstalled, and the first test run
    # (14 Dec 2026, ~01:43 PKT) silently fell back to the old stock
    # photo because PIL was missing at this point.
    _load_pillow()
    try:
        print("Building designed graphic from post theme.")
        return _designed_graphic(topic, post_text)
    except Exception as exc:  # noqa: BLE001 — minimal card, never stock
        print(f"Designed graphic failed, using minimal card: {exc}")
        return _minimal_card(topic)
    headline, _, subtitle = topic.partition(" — ")
    headline = headline.strip()
    subtitle = subtitle.strip()

    # Keywords from the post copy, as Abdullah asked, mapped to visual
    # concepts so the photo stays relevant. Licensed sources only —
    # not Google Images, whose results are mostly copyrighted.
    keywords = _post_keywords(post_text)
    print(f"Image keywords from post: {keywords}")
    visual = {
        "audience": "people meeting", "video": "filming smartphone",
        "dashboard": "charts screen", "dashboards": "charts screen",
        "email": "laptop inbox", "search": "laptop searching",
        "website": "website laptop", "conversion": "online shopping",
        "revenue": "business graphs", "leads": "business meeting",
        "targeting": "professional people office", "content": "creator laptop",
        "analytics": "data charts laptop", "campaign": "marketing team",
        "brand": "business presentation", "customer": "people talking office",
        "customers": "people talking office",
    }
    seed = f"{datetime.date.today().isoformat()}|{headline}|{post_text[:200]}"
    topic_queries = list(PHOTO_QUERIES.get(headline, [headline + " business marketing"]))
    # Rotate which topic search goes first, by date + post.
    rotate = int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(topic_queries)
    queries = topic_queries[rotate:] + topic_queries[:rotate]

    candidates = []
    seen = set()
    for query in queries:
        for candidate in _pexels_candidates(query) + _openverse_candidates(query):
            if candidate["url"] not in seen:
                seen.add(candidate["url"])
                candidates.append(candidate)
        if len(candidates) >= 30:
            break
    # Prefer curated stock libraries (StockSnap / Rawpixel / Pexels)
    # over general Flickr uploads, which are often dated or off-topic
    # and look bad on a mature profile.
    def _quality(candidate):
        url = candidate["url"]
        if "pexels.com" in url:
            return 0
        if "stocksnap.io" in url or "rawpixel.com" in url:
            return 1
        return 2

    candidates.sort(key=_quality)
    print(f"Licensed photo candidates found: {len(candidates)}")

    if candidates:
        # Choose by hash of date + post, not always the first result,
        # so images vary day to day. Try that pick first, then walk
        # through the rest of the pool if a download fails.
        # Only pick from the most relevant few, so variety does not
        # come at the cost of an irrelevant photo.
        start = int(hashlib.sha256(seed.encode()).hexdigest(), 16) % min(8, len(candidates))
        ordered = candidates[start:] + candidates[:start]
        for candidate in ordered:
            url = candidate["url"]
            try:
                photo_res = requests.get(
                    url,
                    headers={"User-Agent": "linkedin-daily-agent/1.0"},
                    timeout=30,
                )
                if (
                    photo_res.status_code != 200
                    or "image" not in photo_res.headers.get("Content-Type", "")
                    or len(photo_res.content) < 30000
                ):
                    continue
                Image, ImageDraw, ImageFont = _load_pillow()
                photo = Image.open(io.BytesIO(photo_res.content)).convert("RGB")
                if photo.size[0] < 900 or photo.size[1] < 450:
                    continue
                w, h = photo.size
                target = 1200 / 627
                if w / h > target:
                    nw = int(h * target)
                    # Vary the crop window by seed, not always centre.
                    offset = int(hashlib.sha256((seed + url).encode()).hexdigest(), 16) % max(1, w - nw + 1)
                    photo = photo.crop((offset, 0, offset + nw, h))
                else:
                    nh = int(w / target)
                    offset = int(hashlib.sha256((seed + url).encode()).hexdigest(), 16) % max(1, h - nh + 1)
                    photo = photo.crop((0, offset, w, offset + nh))
                photo = photo.resize((1200, 627))
                photo = _overlay_text(photo, headline, subtitle, seed=seed)
                buf = io.BytesIO()
                photo.save(buf, format="JPEG", quality=92)
                print(f"Real stock photo used: {url}")
                print(f"Photo credit: {candidate['credit']}")
                return buf.getvalue(), "image/jpeg"
            except Exception as exc:  # noqa: BLE001 — try next photo
                print(f"Stock photo download failed, trying next: {exc}")
                continue
    print("No usable stock photo found, falling back to minimal card.")
    try:
        return _minimal_card(topic)
    except Exception as exc:  # noqa: BLE001 — image is best-effort only
        print(f"Image build error, continuing text-only: {exc}")
        return None, None


image_bytes, image_mime = generate_image(TOPIC, post_text)
if image_bytes:
    print(f"Generated image locally ({len(image_bytes)} bytes, {image_mime}).")
else:
    print("No image generated — publishing text-only.")


# 3. Publish to LinkedIn, with the image when we have one.
# Correct UGC Posts endpoint and payload:
#   POST https://api.linkedin.com/v2/ugcPosts
#   specificContent.com.linkedin.ugc.ShareContent.shareCommentary.text

post_headers = {
    "Authorization": f"Bearer {LINKEDIN_TOKEN}",
    "Content-Type": "application/json",
    "X-Restli-Protocol-Version": "2.0.0",
    "LinkedIn-Version": "202601",
}


def upload_image(image_bytes, mime_type):
    """Register an image upload with LinkedIn, upload the bytes, return the asset URN."""
    reg_res = requests.post(
        "https://api.linkedin.com/v2/assets?action=registerUpload",
        headers=post_headers,
        json={
            "registerUploadRequest": {
                "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
                "owner": user_urn,
                "serviceRelationships": [
                    {
                        "relationshipType": "OWNER",
                        "identifier": "urn:li:userGeneratedContent",
                    }
                ],
            }
        },
        timeout=30,
    )
    if reg_res.status_code not in (200, 201):
        raise RuntimeError(
            f"LinkedIn registerUpload failed ({reg_res.status_code}): {reg_res.text}"
        )
    value = reg_res.json()["value"]
    upload_url = value["uploadMechanism"][
        "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"
    ]["uploadUrl"]
    asset = value["asset"]

    up_res = requests.put(
        upload_url,
        headers={
            "Authorization": f"Bearer {LINKEDIN_TOKEN}",
            "Content-Type": mime_type,
        },
        data=image_bytes,
        timeout=60,
    )
    if up_res.status_code not in (200, 201, 204):
        raise RuntimeError(
            f"LinkedIn image upload failed ({up_res.status_code}): {up_res.text}"
        )
    return asset


share_content = {
    "shareCommentary": {"text": post_text},
    "shareMediaCategory": "NONE",
}

if image_bytes:
    try:
        asset_urn = upload_image(image_bytes, image_mime)
        share_content = {
            "shareCommentary": {"text": post_text},
            "shareMediaCategory": "IMAGE",
            "media": [
                {
                    "status": "READY",
                    "media": asset_urn,
                    "title": {"text": TOPIC.split(" — ")[0]},
                }
            ],
        }
        print(f"Image uploaded to LinkedIn: {asset_urn}")
    except Exception as exc:  # noqa: BLE001 — fall back to text-only
        print(f"Image upload failed, publishing text-only: {exc}")
        share_content = {
            "shareCommentary": {"text": post_text},
            "shareMediaCategory": "NONE",
        }

post_payload = {
    "author": user_urn,
    "lifecycleState": "PUBLISHED",
    "specificContent": {"com.linkedin.ugc.ShareContent": share_content},
    "visibility": {
        "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC",
    },
}

post_res = requests.post(
    "https://api.linkedin.com/v2/ugcPosts",
    headers=post_headers,
    json=post_payload,
    timeout=60,
)
if post_res.status_code not in (200, 201):
    raise RuntimeError(f"LinkedIn Post failed ({post_res.status_code}): {post_res.text}")


print("Successfully published to LinkedIn!")

"""Daily LinkedIn post agent — digital marketing edition, free images.

What it does, every run:
  1. Picks today's topic from a rotating digital-marketing list
     (Google Ads, SEO, AEO, GEO, Meta Ads, LinkedIn Ads, analytics,
     product marketing, websites/CRO, and the other ad platforms).
  2. Writes a short, practical post about that topic with Gemini
     (gemini-3.5-flash-lite — gemini-2.5-flash was retired for new
     users, 404 on 11 Dec 2026). Text generation uses the free
     Gemini tier already in use.
  3. Builds an illustration for the post, free of charge:
     - First, if a free Hugging Face token is set (HF_TOKEN secret,
       free HF account, model black-forest-labs/FLUX.1-schnell),
       it generates a richer AI illustration with that free model.
     - Otherwise it builds a clean card locally with Pillow — no
       paid image model, no extra API key, no per-image cost.
     The card shows only the topic headline and subtitle — no
     author name, no "Digital Marketing" / "Daily Insight" labels.
     Because the text is drawn locally it always renders correctly,
     unlike AI image models that often garble words. If the image
     step fails for any reason, the script still publishes the
     text-only post.
  4. Uploads the image to LinkedIn (registerUpload -> PUT -> ugcPosts
     with shareMediaCategory IMAGE) and publishes the post.

Secrets (GitHub repo Settings > Secrets and variables > Actions):
  GEMINI_API_KEY, LINKEDIN_ACCESS_TOKEN (scopes: openid, profile,
  w_member_social; the token also supplies the person ID, so no
  hard-coded LinkedIn person ID is needed).
"""

import datetime
import io
import os
import textwrap

import requests


GEMINI_KEY = os.environ["GEMINI_API_KEY"].strip()
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"].strip()
# Optional, free: a Hugging Face token (free HF account) for the
# FLUX.1-schnell image model. Leave it unset to use the local Pillow card.
HF_TOKEN = os.environ.get("HF_TOKEN", "").strip()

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
    f"Write a concise, insightful LinkedIn post (under 150 words) sharing a practical, "
    f"specific tip about this digital marketing topic: {TOPIC}. "
    f"Give one concrete example or a number a marketer can actually use — not generic "
    f"advice. Use a natural, conversational tone, as if an experienced digital marketer "
    f"is sharing what actually worked for them. Do not use hashtags, emojis, or robotic "
    f"buzzwords. Start with a strong hook line."
)

gemini_url = (
    "https://generativelanguage.googleapis.com/v1beta/"
    f"models/{TEXT_MODEL}:generateContent"
)

ai_res = requests.post(
    gemini_url,
    params={"key": GEMINI_KEY},
    json={"contents": [{"parts": [{"text": prompt}]}]},
    timeout=60,
)

if ai_res.status_code != 200:
    raise RuntimeError(f"Gemini API failed ({ai_res.status_code}): {ai_res.text}")

try:
    post_text = ai_res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
except (KeyError, IndexError, TypeError) as exc:
    raise RuntimeError(f"Gemini returned an unexpected response: {ai_res.text}") from exc

if not post_text:
    raise RuntimeError("Gemini returned an empty post.")

print("Generated post successfully.")
print(post_text)
print("---")


# 2. Build a free image for the post.
# Returns (image_bytes, mime_type) or (None, None) on any failure —
# a failed image must never kill the daily post.
# Simple platform mark for the local card — a letter tile, not an
# official logo. It gives each topic a recognisable platform cue.
PLATFORM_MARKS = {
    "Google Ads": "G",
    "SEO": "SEO",
    "AEO": "AEO",
    "GEO": "GEO",
    "Meta Ads": "f",
    "LinkedIn Ads": "in",
    "TikTok Ads": "♪",
    "Microsoft Ads": "M",
    "Google Analytics 4": "GA4",
    "Google Search Console": "GSC",
    "Website CRO": "CRO",
    "Product marketing": "PM",
    "Marketing analytics": "↗",
    "Email marketing and marketing automation": "@",
}


def generate_image(topic, post_text=""):
    # Try the free Hugging Face FLUX.1-schnell model first, if a
    # free HF_TOKEN is set. No HF token = skip straight to Pillow.
    # The image prompt includes the post copy, so the illustration
    # resonates with what the post actually says.
    if HF_TOKEN:
        try:
            hf_prompt = (
                f"Clean, modern, professional LinkedIn post illustration that "
                f"visually matches this post copy: {post_text[:400]} "
                f"Topic: {topic}. Flat vector style, deep navy blue background "
                f"with teal and amber accents, minimal abstract dashboard, "
                f"charts and advertising icons. Large bold readable headline "
                f"text, in plain English, exactly: '{topic.split(' — ')[0]}'. "
                f"No other text, no logos, no brand names, no watermark."
            )
            hf_res = requests.post(
                "https://router.huggingface.co/hf-inference/models/"
                "black-forest-labs/FLUX.1-schnell",
                headers={"Authorization": f"Bearer {HF_TOKEN}"},
                json={"inputs": hf_prompt},
                timeout=120,
            )
            if (
                hf_res.status_code == 200
                and "image" in hf_res.headers.get("Content-Type", "")
                and len(hf_res.content) > 10000
            ):
                print("Generated image with free FLUX.1-schnell model.")
                return hf_res.content, "image/jpeg"
            print(
                f"Free HF image failed ({hf_res.status_code}), "
                "falling back to local card."
            )
        except Exception as exc:  # noqa: BLE001 — fall back to Pillow
            print(f"Free HF image error, falling back to local card: {exc}")

    # Local Pillow card — free, no key, no per-image cost.
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        # Pillow is free and open source. The workflow file cannot be
        # updated by this GitHub App (403, no workflow permission), so
        # install it at runtime if the runner does not have it yet.
        try:
            import subprocess
            import sys

            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "--quiet", "Pillow"]
            )
            from PIL import Image, ImageDraw, ImageFont
        except Exception as exc:
            print(f"Pillow not available, publishing text-only: {exc}")
            return None, None

    try:
        width, height = 1200, 627
        headline, _, subtitle = topic.partition(" — ")
        headline = headline.strip()
        subtitle = subtitle.strip()

        # Vertical gradient: deep navy -> dark teal.
        top = (11, 31, 58)
        bottom = (14, 94, 94)
        img = Image.new("RGB", (width, height), top)
        draw = ImageDraw.Draw(img)
        for y in range(height):
            t = y / height
            colour = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            draw.line([(0, y), (width, y)], fill=colour)

        # Decorative circles, top right.
        draw.ellipse([980, -90, 1290, 220], outline=(255, 255, 255), width=2)
        draw.ellipse([1040, -30, 1230, 160], fill=(20, 140, 140))
        draw.ellipse([1120, 40, 1180, 100], fill=(245, 158, 11))

        # Simple rising bar chart, bottom right.
        bars = [70, 110, 150, 195, 240]
        x = 880
        for i, h in enumerate(bars):
            colour = (245, 158, 11) if i == len(bars) - 1 else (45, 180, 170)
            draw.rectangle([x, height - 90 - h, x + 48, height - 90], fill=colour)
            x += 62

        def load_font(bold, size):
            for path in (
                f"/usr/share/fonts/truetype/dejavu/DejaVuSans-{'Bold' if bold else ''}.ttf",
                f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'Bold' if bold else ''}.ttf",
            ):
                try:
                    return ImageFont.truetype(path, size)
                except Exception:
                    continue
            return ImageFont.load_default()

        title_font = load_font(True, 76)
        sub_font = load_font(False, 30)
        small_font = load_font(True, 24)

        # Accent bar only — no author name, no "Digital Marketing" /
        # "Daily Insight" labels on the image, as requested.
        draw.rectangle([80, 110, 150, 120], fill=(245, 158, 11))

        # Platform mark tile, top right — a simple letter tile, not
        # an official logo.
        mark = PLATFORM_MARKS.get(headline, headline[:2])
        mark_font = load_font(True, 64 if len(mark) <= 2 else 40)
        draw.rounded_rectangle([1020, 80, 1120, 180], radius=18, fill=(20, 140, 140))
        bbox = draw.textbbox((0, 0), mark, font=mark_font)
        mw, mh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(
            (1070 - mw / 2 - bbox[0], 130 - mh / 2 - bbox[1]),
            mark,
            font=mark_font,
            fill=(255, 255, 255),
        )

        # Headline, wrapped to fit the left ~70% of the card.
        lines = []
        for raw in textwrap.wrap(headline, width=16):
            lines.append(raw)
        y = 160
        for line in lines[:3]:
            draw.text((80, y), line, font=title_font, fill=(255, 255, 255))
            y += 92

        # Subtitle, wrapped.
        y += 15
        for line in textwrap.wrap(subtitle, width=42)[:2]:
            draw.text((80, y), line, font=sub_font, fill=(200, 230, 230))
            y += 42

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), "image/png"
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

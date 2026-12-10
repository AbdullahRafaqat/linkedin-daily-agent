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
     chosen 11 Dec 2026. No AI-generated illustration, so nothing
     looks AI-generated. It searches Openverse (free, no API key,
     openly licensed photos) for a real photo matching today's
     topic, downloads it, crops it to 1200x627 and overlays the
     topic headline and subtitle with Pillow. No paid image model,
     no extra API key, no per-image cost. The image shows only the
     topic headline and subtitle — no author name, no "Digital
     Marketing" / "Daily Insight" labels. If no photo is found or
     the download fails, it falls back to a clean minimal text card
     built locally with Pillow. If the image step fails entirely,
     the script still publishes the text-only post.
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


# 2. Build the image from a REAL stock photo (Option 1).
# Returns (image_bytes, mime_type) or (None, None) on any failure —
# a failed image must never kill the daily post.
# Photo queries, one per topic — chosen so the photo matches the
# day's topic instead of being a generic image.
PHOTO_QUERIES = {
    "Google Ads": "person using laptop search engine advertising",
    "SEO": "laptop analytics dashboard charts",
    "AEO": "person asking voice assistant smart speaker",
    "GEO": "person using laptop artificial intelligence search",
    "Meta Ads": "person using smartphone social media",
    "LinkedIn Ads": "business professionals meeting office laptop",
    "TikTok Ads": "person filming short video smartphone",
    "Microsoft Ads": "person using laptop search engine",
    "Google Analytics 4": "laptop analytics dashboard charts",
    "Google Search Console": "laptop website analytics",
    "Website CRO": "person using laptop website design",
    "Product marketing": "business team meeting presentation",
    "Marketing analytics": "business team reviewing charts laptop",
    "Email marketing and marketing automation": "person using laptop email marketing",
}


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


def _overlay_text(img, headline, subtitle):
    """Overlay headline + subtitle on a 1200x627 image, like Option 1."""
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img, "RGBA")
    # Dark bands top and bottom so white text stays readable.
    draw.rectangle([0, 0, 1200, 250], fill=(11, 31, 58, 175))
    draw.rectangle([0, 500, 1200, 627], fill=(11, 31, 58, 165))
    draw.rectangle([80, 78, 150, 88], fill=(245, 158, 11))
    # _font needs ImageFont; import it here to keep the helper small.
    from PIL import ImageFont

    title_font = _font(ImageFont, True, 84)
    sub_font = _font(ImageFont, False, 32)
    foot_font = _font(ImageFont, False, 30)
    draw.text((80, 100), headline, font=title_font, fill=(255, 255, 255))
    y = 205
    for line in textwrap.wrap(subtitle, width=48)[:2]:
        draw.text((80, y), line, font=sub_font, fill=(230, 240, 240))
        y += 42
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


def generate_image(topic, post_text=""):
    headline, _, subtitle = topic.partition(" — ")
    headline = headline.strip()
    subtitle = subtitle.strip()
    query = PHOTO_QUERIES.get(headline, headline + " business marketing")
    # Openverse: free, no API key, openly licensed photos.
    try:
        search = requests.get(
            "https://api.openverse.org/v1/images/",
            params={
                "q": query,
                "license_type": "commercial",
                "page_size": 5,
            },
            timeout=30,
        )
        if search.status_code == 200:
            for result in search.json().get("results", []):
                url = result.get("url")
                if not url:
                    continue
                try:
                    photo_res = requests.get(
                        url,
                        headers={"User-Agent": "linkedin-daily-agent/1.0"},
                        timeout=30,
                    )
                    if (
                        photo_res.status_code != 200
                        or "image" not in photo_res.headers.get("Content-Type", "")
                        or len(photo_res.content) < 20000
                    ):
                        continue
                    Image, ImageDraw, ImageFont = _load_pillow()
                    photo = Image.open(io.BytesIO(photo_res.content)).convert("RGB")
                    # Crop to 1200x627.
                    w, h = photo.size
                    target = 1200 / 627
                    if w / h > target:
                        nw = int(h * target)
                        x = (w - nw) // 2
                        photo = photo.crop((x, 0, x + nw, h))
                    else:
                        nh = int(w / target)
                        y = (h - nh) // 2
                        photo = photo.crop((0, y, w, y + nh))
                    photo = photo.resize((1200, 627))
                    photo = _overlay_text(photo, headline, subtitle)
                    buf = io.BytesIO()
                    photo.save(buf, format="JPEG", quality=92)
                    print(f"Real stock photo used: {url}")
                    print(
                        f"Photo credit: {result.get('creator', 'unknown')} "
                        f"({result.get('license', 'unknown')}) — "
                        f"{result.get('foreign_landing_url', '')}"
                    )
                    return buf.getvalue(), "image/jpeg"
                except Exception as exc:  # noqa: BLE001 — try next photo
                    print(f"Stock photo download failed, trying next: {exc}")
                    continue
        print("No usable stock photo found, falling back to minimal card.")
    except Exception as exc:  # noqa: BLE001 — fall back to minimal card
        print(f"Stock photo search failed, falling back to minimal card: {exc}")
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

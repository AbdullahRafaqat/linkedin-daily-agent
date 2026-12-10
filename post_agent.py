"""Daily LinkedIn post agent — digital marketing edition.

What it does, every run:
  1. Picks today's topic from a rotating digital-marketing list
     (Google Ads, SEO, AEO, GEO, Meta Ads, LinkedIn Ads, analytics,
     product marketing, websites/CRO, and the other ad platforms).
  2. Writes a short, practical post about that topic with Gemini
     (gemini-3.5-flash-lite — gemini-2.5-flash was retired for new
     users, 404 on 11 Dec 2026).
  3. Generates a clean, well-designed illustration for the topic with
     Gemini image generation (gemini-3.1-flash-lite-image, Nano Banana
     2 Lite — Google's recommended replacement for gemini-2.5-flash-image).
     NOTE: image generation is a paid Gemini API model with no free
     tier, so if the image call fails (quota / billing / model), the
     script logs a warning and still publishes the text-only post
     instead of failing the whole run.
  4. Uploads the image to LinkedIn (registerUpload -> PUT -> ugcPosts
     with shareMediaCategory IMAGE) and publishes the post.

Secrets (GitHub repo Settings > Secrets and variables > Actions):
  GEMINI_API_KEY, LINKEDIN_ACCESS_TOKEN (scopes: openid, profile,
  w_member_social; the token also supplies the person ID, so no
  hard-coded LinkedIn person ID is needed).
"""

import base64
import datetime
import os

import requests


GEMINI_KEY = os.environ["GEMINI_API_KEY"].strip()
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"].strip()

TEXT_MODEL = "gemini-3.5-flash-lite"
IMAGE_MODEL = "gemini-3.1-flash-lite-image"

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


# 2. Generate a well-designed image for the post.
# Returns (image_bytes, mime_type) or (None, None) on any failure —
# a failed image must never kill the daily post.
def generate_image(topic):
    image_prompt = (
        f"Clean, modern, professional LinkedIn post illustration about {topic}. "
        f"Flat vector style, deep navy blue background with teal and amber accents, "
        f"minimal abstract dashboard, charts, search and advertising icons, generous "
        f"empty space. Large bold readable headline text, in plain English, exactly: "
        f"'{topic.split(' — ')[0]}'. No small body text, no logos, no brand names, "
        f"no people, no faces, no watermark."
    )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        f"models/{IMAGE_MODEL}:generateContent"
    )
    try:
        res = requests.post(
            url,
            params={"key": GEMINI_KEY},
            json={
                "contents": [{"parts": [{"text": image_prompt}]}],
                "generationConfig": {
                    "responseModalities": ["TEXT", "IMAGE"],
                    "imageConfig": {"aspectRatio": "16:9"},
                },
            },
            timeout=120,
        )
        if res.status_code != 200:
            print(f"Image generation failed ({res.status_code}): {res.text[:500]}")
            return None, None
        for part in res.json()["candidates"][0]["content"]["parts"]:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                return base64.b64decode(inline["data"]), inline.get(
                    "mimeType", "image/png"
                )
        print("Image generation returned no image part.")
        return None, None
    except Exception as exc:  # noqa: BLE001 — image is best-effort only
        print(f"Image generation error, continuing text-only: {exc}")
        return None, None


image_bytes, image_mime = generate_image(TOPIC)
if image_bytes:
    print(f"Generated image ({len(image_bytes)} bytes, {image_mime}).")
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

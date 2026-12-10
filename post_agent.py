import os

import requests


GEMINI_KEY = os.environ["GEMINI_API_KEY"].strip()

LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"].strip()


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


# 1. Generate the post using Gemini Free API

prompt = (
    "Write a concise, insightful LinkedIn post (under 150 words) sharing a practical "
    "productivity or tech tip for professionals. Use a natural, conversational tone. "
    "Do not use hashtags, emojis, or robotic buzzwords."
)

# FIX 1 — was "https://googleapis.com" (no model, no generateContent path,
# so every run failed here in 6–16 seconds with a 404).
# Full Gemini generateContent endpoint for gemini-3.5-flash-lite:
# gemini-2.5-flash was retired for new users (404 on 11 Dec 2026), and Google
# directs 2.5-flash callers to gemini-3.5-flash-lite.
gemini_url = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-3.5-flash-lite:generateContent"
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

print("Generated post successfully. Publishing to LinkedIn...")
print(post_text)
print("---")


# 2. Publish to LinkedIn

post_headers = {
    "Authorization": f"Bearer {LINKEDIN_TOKEN}",
    "Content-Type": "application/json",
    "X-Restli-Protocol-Version": "2.0.0",
    "LinkedIn-Version": "202601",
}

# FIX 2 + 3 — was posted to "https://linkedin.com" with a top-level
# "commentary" field, which LinkedIn does not accept.
# Correct UGC Posts endpoint and payload:
#   POST https://api.linkedin.com/v2/ugcPosts
#   specificContent.com.linkedin.ugc.ShareContent.shareCommentary.text
post_payload = {
    "author": user_urn,
    "lifecycleState": "PUBLISHED",
    "specificContent": {
        "com.linkedin.ugc.ShareContent": {
            "shareCommentary": {"text": post_text},
            "shareMediaCategory": "NONE",
        }
    },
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

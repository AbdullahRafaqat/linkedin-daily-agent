import os
import requests

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"].strip()

# 1. Get your LinkedIn Person URN (Use clean headers for /v2/userinfo)
auth_headers = {
    "Authorization": f"Bearer {LINKEDIN_TOKEN}"
}

profile_res = requests.get("https://linkedin.com", headers=auth_headers)
if profile_res.status_code != 200 or not profile_res.text.strip():
    raise RuntimeError(f"Profile fetch failed ({profile_res.status_code}): {profile_res.text}")

user_urn = f"urn:li:person:{profile_res.json()['sub']}"
print(f"Authenticated as: {user_urn}")

# 2. Generate the post using Gemini Free API
prompt = (
    "Write a concise, insightful LinkedIn post (under 150 words) sharing a practical "
    "productivity or tech tip for professionals. Use a natural, conversational tone. "
    "Do not use hashtags, emojis, or robotic buzzwords."
)

gemini_url = f"https://googleapis.com{GEMINI_KEY}"
ai_res = requests.post(gemini_url, json={"contents": [{"parts": [{"text": prompt}]}]})
if ai_res.status_code != 200:
    raise RuntimeError(f"Gemini API failed ({ai_res.status_code}): {ai_res.text}")

post_text = ai_res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

# 3. Publish to LinkedIn (Use versioned Restli headers for /rest/posts)
post_headers = {
    "Authorization": f"Bearer {LINKEDIN_TOKEN}",
    "Content-Type": "application/json",
    "X-Restli-Protocol-Version": "2.0.0",
    "LinkedIn-Version": "202601"
}

post_payload = {
    "author": user_urn,
    "commentary": post_text,
    "visibility": "PUBLIC",
    "distribution": {
        "feedDistribution": "MAIN_FEED",
        "targetEntities": [],
        "thirdPartyDistributionChannels": []
    },
    "lifecycleState": "PUBLISHED",
    "isReshareDisabledByAuthor": False
}

post_res = requests.post("https://linkedin.com", headers=post_headers, json=post_payload)
if post_res.status_code not in (200, 201):
    raise RuntimeError(f"LinkedIn Post failed ({post_res.status_code}): {post_res.text}")

print("Successfully published to LinkedIn!")

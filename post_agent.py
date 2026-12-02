import os
import requests

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"]

headers = {
    "Authorization": f"Bearer {LINKEDIN_TOKEN}",
    "Content-Type": "application/json",
    "X-Restli-Protocol-Version": "2.0.0",
    "LinkedIn-Version": "202411"
}

# 1. Get your LinkedIn Person URN (ID)
profile_res = requests.get("https://linkedin.com", headers=headers)
profile_res.raise_for_status()
user_urn = f"urn:li:person:{profile_res.json()['sub']}"

# 2. Generate the post using Gemini Free API
prompt = (
    "Write a concise, insightful LinkedIn post (under 150 words) sharing a practical "
    "productivity or tech tip for professionals. Use a natural, conversational tone. "
    "Do not use hashtags, emojis, or robotic buzzwords."
)

gemini_url = f"https://googleapis.com{GEMINI_KEY}"
ai_res = requests.post(gemini_url, json={"contents": [{"parts": [{"text": prompt}]}]})
ai_res.raise_for_status()
post_text = ai_res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

# 3. Publish to LinkedIn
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

post_res = requests.post("https://linkedin.com", headers=headers, json=post_payload)
post_res.raise_for_status()
print("Successfully published to LinkedIn!")

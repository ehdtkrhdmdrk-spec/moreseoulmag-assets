"""Collect recent posts + engagement of other magazines via Instagram Graph API Business Discovery.

Env: IG_TOKEN (long-lived user or system-user token), IG_USER_ID (moreseoulmag's IG business user id)
Output: data/competitors/YYYY-MM-DD.json
Shares/saves are owner-only, so they are not available for other accounts.
"""
import datetime, json, os, sys, urllib.parse, urllib.request

ACCOUNTS = ["eyesmag", "dailyfashion_news", "fastpapermag"]
API = "https://graph.facebook.com/v25.0"
FIELDS = "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count,view_count,reposts_count"


def get(user_id, token, username):
    f = f"business_discovery.username({username}){{username,followers_count,media_count,media.limit(25){{{FIELDS}}}}}"
    url = f"{API}/{user_id}?" + urllib.parse.urlencode({"fields": f, "access_token": token})
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)["business_discovery"]


def main():
    token, uid = os.environ.get("IG_TOKEN"), os.environ.get("IG_USER_ID")
    if not token or not uid:
        print("IG_TOKEN / IG_USER_ID not set - skipping"); return
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst).date().isoformat()
    out = {"collected_at": datetime.datetime.now(kst).isoformat(), "accounts": {}}
    for u in ACCOUNTS:
        try:
            out["accounts"][u] = get(uid, token, u)
        except Exception as e:  # keep going if one account fails
            out["accounts"][u] = {"error": str(e)}
    os.makedirs("data/competitors", exist_ok=True)
    p = f"data/competitors/{today}.json"
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(p)


if __name__ == "__main__":
    main()

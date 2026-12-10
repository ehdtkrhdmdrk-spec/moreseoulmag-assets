"""Collect recent posts + engagement of other magazines via Instagram Graph API Business Discovery.

Env: IG_TOKEN (system-user token, no expiry). IG_USER_ID optional - found automatically via the token.
Output: data/competitors/YYYY-MM-DD.json
Shares/saves are owner-only, so they are not available for other accounts.
"""
import datetime, json, os, sys, urllib.parse, urllib.request

ACCOUNTS = ["eyesmag", "dailyfashion_news", "fastpapermag", "dailybeauty.drop", "moreseoulmag",
            "allkpop", "soompi", "koreaboo", "kbizoom",
            "hypebeastkr", "millionhiphop",
            # 카테고리 레퍼런스(12/9 운영자: 뷰티·패션은 정보성 필수) — 수집 실패 계정은 다음 날 정리
            "hwahae_official", "glowpick_official", "allurekorea", "cosmopolitankorea",
            "musinsa.official", "29cm.official", "wkorea", "kream.co.kr",
            "jazz.curation.daily"]  # 12/11 운영자 공유(영상 형식 참고)  # 12/9 운영자 추가 레퍼런스  # overseas K-pop media: what the world picked up
API = "https://graph.facebook.com/v25.0"
FIELDS = "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count,view_count,reposts_count"


def get(user_id, token, username):
    f = f"business_discovery.username({username}){{username,followers_count,media_count,media.limit(25){{{FIELDS}}}}}"
    url = f"{API}/{user_id}?" + urllib.parse.urlencode({"fields": f, "access_token": token})
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)["business_discovery"]


def find_user_id(token):
    url = f"{API}/me/accounts?" + urllib.parse.urlencode(
        {"fields": "instagram_business_account{id,username}", "access_token": token})
    with urllib.request.urlopen(url, timeout=30) as r:
        for page in json.load(r).get("data", []):
            ig = page.get("instagram_business_account") or {}
            if ig.get("username") == "moreseoulmag" or ig.get("id"):
                return ig["id"]
    raise SystemExit("moreseoulmag Instagram account not found for this token")


def main():
    token = os.environ.get("IG_TOKEN")
    if not token:
        print("IG_TOKEN not set - skipping"); return
    uid = os.environ.get("IG_USER_ID") or find_user_id(token)
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst).date().isoformat()
    out = {"collected_at": datetime.datetime.now(kst).isoformat(), "accounts": {}}
    for u in ACCOUNTS:
        try:
            out["accounts"][u] = get(uid, token, u)
        except Exception as e:  # keep going if one account fails
            out["accounts"][u] = {"error": str(e)}
    # optional: top posts for hashtags (reference hunting). HASHTAGS="jhope,제이홉"
    for tag in [h.strip().lstrip("#") for h in os.environ.get("HASHTAGS", "").split(",") if h.strip()]:
        try:
            q = urllib.parse.urlencode({"user_id": uid, "q": tag, "access_token": token})
            with urllib.request.urlopen(f"{API}/ig_hashtag_search?{q}", timeout=30) as r:
                hid = json.load(r)["data"][0]["id"]
            q = urllib.parse.urlencode({"user_id": uid, "limit": 50, "access_token": token,
                "fields": "id,caption,media_type,timestamp,permalink,like_count,comments_count"})
            with urllib.request.urlopen(f"{API}/{hid}/top_media?{q}", timeout=30) as r:
                out.setdefault("hashtags", {})[tag] = json.load(r).get("data", [])
        except Exception as e:
            body = getattr(e, "read", lambda: b"")().decode("utf-8", "ignore")[:300]
            out.setdefault("hashtags", {})[tag] = {"error": f"{e} {body}"}
    os.makedirs("data/competitors", exist_ok=True)
    p = f"data/competitors/{today}.json"
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(p)


if __name__ == "__main__":
    main()

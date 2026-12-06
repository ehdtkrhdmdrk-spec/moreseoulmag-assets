"""Collect YouTube trending (KR) via YouTube Data API v3 (free quota: 10,000 units/day; this uses ~3).

Env: YT_API_KEY. Output: data/youtube/YYYY-MM-DD.json
- mostPopular KR overall, Music (10), Entertainment (24): title, channel, views, likes, comments, publishedAt, duration
"""
import datetime, json, os, urllib.parse, urllib.request

API = "https://www.googleapis.com/youtube/v3/videos"


def popular(key, category=None):
    q = {"part": "snippet,statistics,contentDetails", "chart": "mostPopular",
         "regionCode": "KR", "maxResults": 50, "key": key}
    if category:
        q["videoCategoryId"] = category
    with urllib.request.urlopen(API + "?" + urllib.parse.urlencode(q), timeout=30) as r:
        items = json.load(r).get("items", [])
    out = []
    for rank, v in enumerate(items, 1):
        s, st = v["snippet"], v.get("statistics", {})
        out.append({"rank": rank, "id": v["id"], "title": s["title"], "channel": s["channelTitle"],
                    "published": s["publishedAt"], "duration": v["contentDetails"]["duration"],
                    "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0) or 0),
                    "comments": int(st.get("commentCount", 0) or 0),
                    "tags": s.get("tags", [])[:10]})
    return out


def main():
    key = os.environ.get("YT_API_KEY")
    if not key:
        print("YT_API_KEY not set - skipping"); return
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst).date().isoformat()
    data = {"collected_at": datetime.datetime.now(kst).isoformat()}
    for name, cat in (("all", None), ("music", "10"), ("entertainment", "24")):
        try:
            data[name] = popular(key, cat)
        except Exception as e:
            data[name] = {"error": str(e)}
    os.makedirs("data/youtube", exist_ok=True)
    p = f"data/youtube/{today}.json"
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(p)


if __name__ == "__main__":
    main()

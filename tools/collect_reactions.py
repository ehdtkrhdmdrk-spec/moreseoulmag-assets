"""해외 반응 수집 (GitHub Actions에서 실행, 무료).

입력: data/reactions/topics.json  (Claude가 매일 후보 주제마다 작성)
  [{"slug": "avengers-korea", "en": "Chris Evans Chris Hemsworth Korea", "ja": "クリス・エヴァンス 来韓",
    "zh": "克里斯伊凡 韓國", "published_after_days": 5}]
출력: data/reactions/YYYY-MM-DD-<slug>.json
  - youtube: 언어권별(en/ja/zh) 조회수 상위 영상(조회·좋아요·댓글 수) + 상위 댓글(좋아요순)
  - news: Google News RSS (en-US / ja-JP / zh-TW) 현지 매체 헤드라인·매체명·날짜
  - reddit: 검색 상위 글(제목·추천 수·댓글 수·서브레딧). 차단되면 error만 기록
Env: YT_API_KEY. 실패한 소스는 error 필드에 이유를 남기고 계속 진행한다(없는 반응을 만들어내지 않는다).
"""
import datetime, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (compatible; moreseoulmag-reactions/1.0)"
YT = "https://www.googleapis.com/youtube/v3/"
LOCALES = {"ko": ("ko", "KR", "KR:ko"), "en": ("en-US", "US", "US:en"), "ja": ("ja", "JP", "JP:ja"), "zh": ("zh-TW", "TW", "TW:zh-Hant")}


def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for wait in (0, 8, 20):  # 429(요청 과다)면 잠시 쉬고 재시도
        time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait == 20:
                raise


def yt_videos(key, query, lang, days):
    after = (datetime.datetime.utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = {"part": "snippet", "q": query, "type": "video", "order": "viewCount", "maxResults": 8,
         "publishedAfter": after, "relevanceLanguage": lang, "key": key}
    ids = [i["id"]["videoId"] for i in json.loads(get(YT + "search?" + urllib.parse.urlencode(q))).get("items", [])]
    if not ids:
        return []
    q = {"part": "snippet,statistics", "id": ",".join(ids), "key": key}
    out = []
    for v in json.loads(get(YT + "videos?" + urllib.parse.urlencode(q))).get("items", []):
        st = v["statistics"]
        item = {"id": v["id"], "url": "https://www.youtube.com/watch?v=" + v["id"], "title": v["snippet"]["title"],
                "channel": v["snippet"]["channelTitle"], "published": v["snippet"]["publishedAt"],
                "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0) or 0),
                "comment_count": int(st.get("commentCount", 0) or 0), "top_comments": []}
        if item["comment_count"]:
            try:
                cq = {"part": "snippet", "videoId": v["id"], "order": "relevance", "maxResults": 30,
                      "textFormat": "plainText", "key": key}
                cs = json.loads(get(YT + "commentThreads?" + urllib.parse.urlencode(cq))).get("items", [])
                cm = [{"likes": c["snippet"]["topLevelComment"]["snippet"]["likeCount"],
                       "text": c["snippet"]["topLevelComment"]["snippet"]["textDisplay"][:300]} for c in cs]
                item["top_comments"] = sorted(cm, key=lambda x: -x["likes"])[:8]
            except Exception as e:
                item["comments_error"] = str(e)[:120]
        out.append(item)
    return sorted(out, key=lambda x: -x["views"])[:6]


def news(query, loc):
    hl, gl, ceid = LOCALES[loc]
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query + " when:7d", "hl": hl, "gl": gl, "ceid": ceid})
    root = ET.fromstring(get(url))
    out = []
    for it in root.iter("item"):
        src = it.find("source")
        out.append({"title": it.findtext("title"), "source": src.text if src is not None else None,
                    "published": it.findtext("pubDate"), "link": it.findtext("link")})
        if len(out) >= 10:
            break
    return out


def reddit(query):
    q = urllib.parse.urlencode({"q": query, "sort": "top", "t": "week", "limit": 10})
    last = None
    for host in ("https://old.reddit.com", "https://www.reddit.com"):
        try:
            d = json.loads(get(host + "/search.json?" + q))
            break
        except Exception as e:
            last = e
    else:
        raise last
    return [{"subreddit": c["data"]["subreddit"], "title": c["data"]["title"], "score": c["data"]["score"],
             "comments": c["data"]["num_comments"], "url": "https://www.reddit.com" + c["data"]["permalink"]}
            for c in d["data"]["children"]]


def main():
    key = os.environ.get("YT_API_KEY")
    topics = json.load(open("data/reactions/topics.json", encoding="utf-8"))
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst).date().isoformat()
    for t in topics:
        res = {"collected_at": datetime.datetime.now(kst).isoformat(), "topic": t, "youtube": {}, "news": {}, "reddit": None}
        for lang in ("en", "ja", "zh", "ko"):
            q = t.get(lang)
            if not q:
                continue
            try:
                res["youtube"][lang] = yt_videos(key, q, {"zh": "zh-Hant"}.get(lang, lang), t.get("published_after_days", 5)) if key else {"error": "no YT_API_KEY"}
            except Exception as e:
                res["youtube"][lang] = {"error": str(e)[:200]}
            time.sleep(3)
            try:
                res["news"][lang] = news(q, lang) if lang != "ko" else []
            except Exception as e:
                res["news"][lang] = {"error": str(e)[:200]}
        try:
            res["reddit"] = reddit(t.get("en", ""))
        except Exception as e:
            res["reddit"] = {"error": str(e)[:200]}
        os.makedirs("data/reactions", exist_ok=True)
        p = f"data/reactions/{today}-{re.sub(r'[^a-z0-9-]', '', t['slug'])}.json"
        json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(p)


if __name__ == "__main__":
    main()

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
LOCALES = {"ko": ("ko", "KR", "KR:ko"), "en": ("en-US", "US", "US:en"), "ja": ("ja", "JP", "JP:ja"), "zh": ("zh-TW", "TW", "TW:zh-Hant"),
           "es": ("es-419", "MX", "MX:es-419"), "pt": ("pt-BR", "BR", "BR:pt-419"), "th": ("th", "TH", "TH:th"),
           "id": ("id", "ID", "ID:id"), "vi": ("vi", "VN", "VN:vi")}


def get(url, timeout=30, headers=None):
    req = urllib.request.Request(url, headers=dict({"User-Agent": UA}, **(headers or {})))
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


def find_key(o, key, out):
    if isinstance(o, dict):
        if key in o:
            out.append(o)
        for v in o.values():
            find_key(v, key, out)
    elif isinstance(o, list):
        for v in o:
            find_key(v, key, out)
    return out


def yahoo_realtime(query):
    """Yahoo! JAPAN リアルタイム検索: 일본 X(트위터) 공개 글 모음. 좋아요·RT 순으로 정렬."""
    html = get("https://search.yahoo.co.jp/realtime/search?" + urllib.parse.urlencode({"p": query, "ei": "UTF-8"})).decode("utf-8", "ignore")
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return {"error": "no __NEXT_DATA__"}
    posts = find_key(json.loads(m.group(1)), "displayText", [])
    out = [{"text": re.sub(r"\t?(START|END)\t?", "", re.sub(r"<[^>]+>", "", p.get("displayText", "")))[:200], "likes": p.get("likesCount", 0),
            "rt": p.get("rtCount", 0), "at": p.get("createdAt")} for p in posts]
    seen, res = set(), []
    for x in sorted(out, key=lambda x: -((x["likes"] or 0) + (x["rt"] or 0))):
        if x["text"] not in seen:
            seen.add(x["text"]); res.append(x)
    return res[:12]


def ptt(query, boards):
    """PTT(대만) 게시판 검색: 제목·추천수(推)·날짜. 본문 댓글은 가져오지 않는다."""
    out = {}
    for b in boards:
        html = get("https://www.ptt.cc/bbs/%s/search?q=%s" % (b, urllib.parse.quote(query)), headers={"Cookie": "over18=1"}).decode("utf-8", "ignore")
        rows = []
        for blk in re.findall(r'<div class="r-ent">(.*?)</div>\s*</div>', html, re.S):
            ti = re.search(r'<a href="(/bbs/[^"]+)">([^<]+)</a>', blk)
            nr = re.search(r'<div class="nrec">(?:<span[^>]*>([^<]*)</span>)?', blk)
            dt = re.search(r'<div class="date">\s*([^<]+)</div>', blk)
            if ti:
                rows.append({"title": ti.group(2).strip(), "push": (nr.group(1) if nr and nr.group(1) else "0"),
                             "date": dt.group(1).strip() if dt else None, "url": "https://www.ptt.cc" + ti.group(1)})
        rows = rows[:10]
        # 추천 많은 글 2개의 댓글(推/噓)을 가져온다(아이디는 저장하지 않음)
        def pv(r):
            return 100 if r["push"] == "爆" else int(r["push"]) if r["push"].isdigit() else 0
        for r in sorted(rows, key=lambda r: -pv(r))[:2]:
            try:
                art = get(r["url"], headers={"Cookie": "over18=1"}).decode("utf-8", "ignore")
                cm = re.findall(r'<span class="[^"]*push-tag">([^<]*)</span>.*?<span class="[^"]*push-content">:?\s*([^<]*)</span>', art, re.S)
                r["comments"] = [{"tag": a.strip(), "text": c.strip()[:80]} for a, c in cm if c.strip()][:25]
            except Exception as e:
                r["comments_error"] = str(e)[:100]
        out[b] = rows
    return out


def filmarks(query):
    """Filmarks(일본) 검색 첫 결과의 평점·리뷰 수(best effort)."""
    html = get("https://filmarks.com/search/dramas?q=" + urllib.parse.quote(query)).decode("utf-8", "ignore")
    m = re.search(r'href="(/dramas/\d+/\d+)"', html)
    if not m:
        return {"error": "no result"}
    page = get("https://filmarks.com" + m.group(1)).decode("utf-8", "ignore")
    title = re.search(r"<title>([^<]+)</title>", page)
    if title and query.split()[0][:3] not in title.group(1):
        return {"error": "첫 결과가 다른 작품: " + title.group(1)[:40]}
    score = re.search(r'c2-rating-l__text">\s*([\d.]+)', page) or re.search(r'"ratingValue":\s*"?([\d.]+)', page)
    cnt = re.search(r'"ratingCount":\s*"?(\d+)', page) or re.search(r'"reviewCount":\s*"?(\d+)', page)
    return {"url": "https://filmarks.com" + m.group(1), "title": title.group(1)[:80] if title else None,
            "score": score.group(1) if score else None, "count": cnt.group(1) if cnt else None}


def tudum(title):
    """Netflix Tudum 한국 TOP10 페이지에서 해당 작품 주변 텍스트(순위·주간 시청)."""
    html = get("https://www.netflix.com/tudum/top10/south-korea").decode("utf-8", "ignore")
    i = html.find(title)
    return {"found": i >= 0, "snippet": re.sub(r"<[^>]+>", " ", html[max(0, i - 200): i + 600])[:500] if i >= 0 else None}


def main():
    key = os.environ.get("YT_API_KEY")
    topics = json.load(open("data/reactions/topics.json", encoding="utf-8"))
    kst = datetime.timezone(datetime.timedelta(hours=9))
    today = datetime.datetime.now(kst).date().isoformat()
    for t in topics:
        res = {"collected_at": datetime.datetime.now(kst).isoformat(), "topic": t, "youtube": {}, "news": {}, "reddit": None}
        for lang in ("en", "ja", "zh", "es", "pt", "th", "id", "vi", "ko"):  # 키가 있는 언어만 수집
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
        for name, fn in (("yahoo_realtime_jp", lambda: yahoo_realtime(t["ja_social"] if t.get("ja_social") else t.get("ja", ""))),
                         ("ptt_tw", lambda: ptt(t.get("ptt_q") or t.get("zh", ""), t.get("ptt_boards", ["KoreaDrama", "KoreaStar"]))),
                         ("filmarks_jp", lambda: filmarks(t["filmarks_q"]) if t.get("filmarks_q") else {"skipped": True}),
                         ("tudum_kr", lambda: tudum(t["tudum_title"]) if t.get("tudum_title") else {"skipped": True})):
            try:
                res[name] = fn()
            except Exception as e:
                res[name] = {"error": str(e)[:200]}
        os.makedirs("data/reactions", exist_ok=True)
        p = f"data/reactions/{today}-{re.sub(r'[^a-z0-9-]', '', t['slug'])}.json"
        json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(p)


if __name__ == "__main__":
    main()

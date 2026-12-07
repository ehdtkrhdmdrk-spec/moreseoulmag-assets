"""Actions에서 어떤 해외 반응 소스가 읽히는지 점검 → data/reactions/probe.json (공개 페이지 GET만)"""
import json, os, urllib.request, urllib.parse
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
q = urllib.parse.quote
def t(name, url, headers=None):
    h = {"User-Agent": UA}; h.update(headers or {})
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=25)
        b = r.read(); return {"name": name, "ok": True, "status": r.status, "bytes": len(b), "head": b[:300].decode("utf-8", "ignore")}
    except Exception as e:
        return {"name": name, "ok": False, "err": str(e)[:150]}
tests = [
 ("bluesky_public", "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?q=" + q("Chris Hemsworth Korea") + "&limit=10&sort=top"),
 ("ptt_search", "https://www.ptt.cc/bbs/KoreaDrama/search?q=" + q("罪藍之路"), {"Cookie": "over18=1"}),
 ("dcard", "https://www.dcard.tw/service/api/v2/search/posts?query=" + q("罪藍之路") + "&limit=10"),
 ("reddit_rss", "https://www.reddit.com/search.rss?q=" + q("The Blue Road") + "&sort=top&t=week"),
 ("yahoo_jp_realtime", "https://search.yahoo.co.jp/realtime/search?p=" + q("ブルーロード 永山瑛太") + "&ei=UTF-8"),
 ("yahoo_chiebukuro", "https://chiebukuro.yahoo.co.jp/search?p=" + q("韓国ドラマ ブルーロード")),
 ("filmarks", "https://filmarks.com/search/dramas?q=" + q("ブルーロード")),
 ("mydramalist", "https://mydramalist.com/search?q=" + q("The Blue Road")),
 ("imdb_find", "https://www.imdb.com/find/?q=" + q("The Blue Road")),
 ("letterboxd", "https://letterboxd.com/search/" + q("The Blue Road") + "/"),
 ("mastodon_search", "https://mastodon.social/api/v2/search?q=" + q("Blue Road kdrama") + "&type=statuses"),
 ("tudum_top10", "https://www.netflix.com/tudum/top10/south-korea"),
 ("flixpatrol", "https://flixpatrol.com/title/the-blue-road/"),
]
out = [t(*x) for x in tests]
os.makedirs("data/reactions", exist_ok=True)
json.dump(out, open("data/reactions/probe.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for o in out: print(o["name"], o["ok"], o.get("status"), o.get("bytes"), o.get("err", ""))

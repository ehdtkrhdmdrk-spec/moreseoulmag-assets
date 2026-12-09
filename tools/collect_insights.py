"""Collect insights for every @moreseoulmag post (Buffer, API auto-publish or manual upload alike).

Writes:
  data/insights/YYYY-MM-DD.json  raw per-post numbers
  data/insights/latest.json      same, fixed name
  data/insights/summary.md       what drives reach and follows (by format, time slot, hook length)
Needs IG_TOKEN (instagram_basic + instagram_manage_insights). IG_USER_ID optional.
"""
import collections, datetime, json, os, statistics, sys, urllib.error, urllib.parse, urllib.request

API = "https://graph.facebook.com/v25.0"
KST = datetime.timezone(datetime.timedelta(hours=9))
REEL_METRICS = ["reach", "views", "likes", "comments", "saved", "shares", "total_interactions",
                "ig_reels_avg_watch_time", "ig_reels_video_view_total_time", "follows"]
FEED_METRICS = ["reach", "views", "likes", "comments", "saved", "shares", "total_interactions",
                "follows", "profile_visits"]


def get(path, params):
    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{path}: {e.code} {e.read().decode()[:300]}")


def user_id(token):
    if os.environ.get("IG_USER_ID"):
        return os.environ["IG_USER_ID"]
    for page in get("me/accounts", {"fields": "instagram_business_account{id}", "access_token": token}).get("data", []):
        if (page.get("instagram_business_account") or {}).get("id"):
            return page["instagram_business_account"]["id"]
    sys.exit("Instagram account not found")


def insights(mid, metrics, token):
    """Ask for all metrics at once; if Meta rejects one, fall back to asking one by one."""
    def parse(res):
        return {d["name"]: (d.get("values") or [{}])[0].get("value", d.get("total_value", {}).get("value"))
                for d in res.get("data", [])}
    try:
        return parse(get(f"{mid}/insights", {"metric": ",".join(metrics), "access_token": token}))
    except RuntimeError:
        out = {}
        for m in metrics:
            try:
                out.update(parse(get(f"{mid}/insights", {"metric": m, "access_token": token})))
            except RuntimeError:
                pass
        return out


def slot(ts):
    h = ts.hour + ts.minute / 60
    for name, (a, b) in {"08시": (6, 10), "12시": (11, 14.5), "18시": (17, 19.5), "20시": (19.5, 21), "21시30": (21, 24)}.items():
        if a <= h < b:
            return name
    return "기타"


def main():
    token = os.environ.get("IG_TOKEN") or sys.exit("IG_TOKEN missing")
    uid = user_id(token)
    media = get(f"{uid}/media", {"fields": "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
                                 "limit": 50, "access_token": token}).get("data", [])
    rows = []
    for m in media:
        reel = m.get("media_product_type") == "REELS"
        ins = insights(m["id"], REEL_METRICS if reel else FEED_METRICS, token)
        ts = datetime.datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00")).astimezone(KST)
        first = (m.get("caption") or "").strip().split("\n")[0]
        try:
            poll = get(f"{m['id']}/poll_attachment", {"access_token": token})
        except RuntimeError:
            poll = None
        rows.append({**m, "poll": poll, "kst": ts.isoformat(), "format": "릴스" if reel else "카드", "slot": slot(ts),
                     "first_line": first, "first_len": len(first), "insights": ins})
    today = datetime.datetime.now(KST).strftime("%Y-%m-%d")
    os.makedirs("data/insights", exist_ok=True)
    blob = {"collected_at": datetime.datetime.now(KST).isoformat(), "posts": rows}
    for p in (f"data/insights/{today}.json", "data/insights/latest.json"):
        json.dump(blob, open(p, "w"), ensure_ascii=False, indent=1)
    open("data/insights/summary.md", "w").write(summary(rows))
    print(f"{len(rows)} posts")


def v(r, k):
    return r["insights"].get(k) or 0


def summary(rows):
    L = [f"# 게시물 인사이트 요약 ({datetime.datetime.now(KST):%Y-%m-%d %H:%M} KST, 최근 {len(rows)}개)", "",
         "팔로우 전환 = follows ÷ reach. 표본이 작으니 2주 이상 같은 결과일 때만 규칙으로 삼는다.", ""]

    def group(key, title):
        g = collections.defaultdict(list)
        for r in rows:
            g[key(r)].append(r)
        L.append(f"## {title}")
        L.append("| 구분 | 개수 | 평균 도달 | 평균 저장 | 평균 공유 | 팔로우 합 | 팔로우 전환 |")
        L.append("|---|---|---|---|---|---|---|")
        for k, rs in sorted(g.items(), key=lambda x: -statistics.mean(v(r, "reach") for r in x[1])):
            reach = sum(v(r, "reach") for r in rs)
            f = sum(v(r, "follows") for r in rs)
            L.append(f"| {k} | {len(rs)} | {statistics.mean(v(r,'reach') for r in rs):.0f} | "
                     f"{statistics.mean(v(r,'saved') for r in rs):.1f} | {statistics.mean(v(r,'shares') for r in rs):.1f} | "
                     f"{f} | {(f / reach * 100 if reach else 0):.2f}% |")
        L.append("")

    group(lambda r: r["format"], "형식별")
    group(lambda r: r["slot"], "시간대별")
    group(lambda r: "첫 줄 20자 이하" if r["first_len"] <= 20 else "첫 줄 21자 이상", "캡션 첫 줄 길이별")
    L.append("## 게시물별 (도달순)")
    L.append("| 게시 시각 | 형식 | 첫 줄 | 도달 | 조회 | 저장 | 공유 | 팔로우 | 평균 시청(초) |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: -v(r, "reach")):
        w = r["insights"].get("ig_reels_avg_watch_time")
        L.append(f"| {r['kst'][5:16]} | {r['format']} | {r['first_line'][:30]} | {v(r,'reach')} | {v(r,'views')} | "
                 f"{v(r,'saved')} | {v(r,'shares')} | {v(r,'follows')} | {'' if w is None else round(w/1000,1)} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()

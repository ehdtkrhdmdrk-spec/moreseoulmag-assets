"""Publish approved Reels with Instagram audio via the Graph API (Content Publishing + Audio API).

Modes:
  python3 tools/publish_reels.py publish            # publish every approved queue/reels/*.json whose publish_at has passed
  python3 tools/publish_reels.py search "<query>"   # search audio (music + original_sound), save data/audio/search-*.json
  python3 tools/publish_reels.py trending           # trending audio (no query)

Queue file (queue/reels/<name>.json), written by Claude only after the operator says OK:
  {"publish_at": "2026-12-08T08:00:00+09:00", "video_url": "<raw.githubusercontent commit-SHA url>",
   "caption": "...", "approved": true,
   "audio_id": "<id from search>"            # or "audio_search": "aespa Kiss N Tell" (first music hit is used)
   "audio_volume": 100, "video_volume": 1,   # our videos are silent, so the music carries the reel
   "poll": {"option_a": "크러쉬", "option_b": "박재범"}}  # optional caption poll, 2~4 options, 25 chars each
Needs IG_TOKEN with instagram_basic + instagram_content_publish (Facebook Login). IG_USER_ID optional.
"""
import datetime, glob, json, os, shutil, sys, time, urllib.parse, urllib.request, urllib.error

API = "https://graph.facebook.com/v25.0"
KST = datetime.timezone(datetime.timedelta(hours=9))


def call(method, path, params):
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    req = urllib.request.Request(url + ("" if method == "POST" else "?" + data.decode()),
                                 data=data if method == "POST" else None, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path}: {e.code} {e.read().decode()[:500]}")


ALLOWED_USERNAME = "moreseoulmag"  # rule: post ONLY to this account, never to any other linked Instagram account


def user_id(token):
    uid = os.environ.get("IG_USER_ID")
    if uid:
        name = call("GET", uid, {"fields": "username", "access_token": token}).get("username")
        if name != ALLOWED_USERNAME:
            raise SystemExit(f"IG_USER_ID is @{name}, not @{ALLOWED_USERNAME}: refusing to post")
        return uid
    for page in call("GET", "me/accounts", {"fields": "instagram_business_account{id,username}", "access_token": token}).get("data", []):
        ig = page.get("instagram_business_account") or {}
        if ig.get("id") and ig.get("username") == ALLOWED_USERNAME:
            return ig["id"]
    raise SystemExit(f"Instagram account @{ALLOWED_USERNAME} not found for this token: refusing to post to another account")


def search(token, uid, query=None):
    out = {}
    for t in ("music", "original_sound"):
        p = {"audio_type": t, "user_id": uid, "access_token": token}
        if query:
            p["search_query"] = query
        try:
            out[t] = call("GET", "ig_audio", p).get("audio", [])
        except RuntimeError as e:
            out[t] = {"error": str(e)}
    return out


def is_audio_error(e):
    # 12/18: 2207065 "audio_id은(는) REELS 미디어 유형에 지원되지 않는 매개변수" for an audio that later lost API use
    s = str(e)
    return "2207065" in s or "audio" in s.lower()


def last_good_audio():
    """audio_ids that actually published via the API, newest first (queue/reels/done)."""
    out = []
    for f in sorted(glob.glob("queue/reels/done/*.json"), reverse=True):
        r = (json.load(open(f, encoding="utf-8")).get("result") or {})
        if r.get("audio_id") and r.get("media_audio_type") == "MUSIC" and r["audio_id"] not in out:
            out.append(r["audio_id"])
    return out


def retry_with_other_audio(token, uid, job, params, bad_id, err):
    """Never lose the post because of one audio: 1) same song re-searched (fresh audio_id),
    2) music that already published fine via the API. Records what was used in job["audio_fallback"]."""
    cands = []
    title = job.get("audio_title") or job.get("audio_search")
    if title:
        hits = search(token, uid, title).get("music") or []
        if isinstance(hits, list):
            # same song only: search returns loose matches (12/18 "The End Of The World" → "To The End")
            norm = lambda s: "".join(c for c in (s or "").lower() if c.isalnum())
            song = norm(title.split(" - ")[0])
            cands += [(h["audio_id"], f'{h.get("title")} - {h.get("display_artist")} (재검색)') for h in hits
                      if song and norm(h.get("title")) and (norm(h.get("title")).startswith(song) or song.startswith(norm(h.get("title"))))][:3]
    cands += [(a, "최근 게시 성공 음원") for a in last_good_audio()[:3]]
    tried = {str(bad_id)}
    errors = [f"{bad_id}: {str(err)[:160]}"]
    for aid, label in cands:
        if str(aid) in tried:
            continue
        tried.add(str(aid))
        params["audio_configuration"] = json.dumps({"audio_id": aid,
                                                    "audio_volume": job.get("audio_volume", 100),
                                                    "video_volume": job.get("video_volume", 1)})
        try:
            cid = call("POST", f"{uid}/media", params)["id"]
            job["audio_fallback"] = {"rejected_audio_id": bad_id, "used_audio_id": aid, "used": label}
            return cid, aid
        except RuntimeError as e2:
            errors.append(f"{aid}: {str(e2)[:160]}")
            if not is_audio_error(e2):
                raise
    raise RuntimeError("all audio candidates rejected: " + " | ".join(errors))


def publish_one(token, uid, job):
    audio_id = job.get("audio_id")
    if not audio_id and job.get("audio_search"):
        hits = search(token, uid, job["audio_search"]).get("music") or []
        if isinstance(hits, list) and hits:
            audio_id = hits[0]["audio_id"]
            job["audio_used"] = {k: hits[0].get(k) for k in ("audio_id", "title", "display_artist")}
    params = {"media_type": "REELS", "video_url": job["video_url"], "caption": job.get("caption", ""),
              "share_to_feed": "true", "access_token": token}
    # never an empty grid cover (운영자 12/11): explicit cover image, else a frame where the hook is on screen
    if job.get("cover_url"):
        params["cover_url"] = job["cover_url"]
    else:
        params["thumb_offset"] = str(job.get("thumb_offset", 1500))
    if audio_id:
        params["audio_configuration"] = json.dumps({"audio_id": audio_id,
                                                    "audio_volume": job.get("audio_volume", 100),
                                                    "video_volume": job.get("video_volume", 1)})
    if job.get("trial"):  # trial reel: shown to non-followers first (API since 2025-12-03)
        params["trial_params"] = json.dumps({"graduation_strategy": job["trial"]})
    poll = job.get("poll")  # caption add-on poll (2026-09 API): {"option_a": "...", "option_b": "...", ...}
    if poll:
        params["poll_attachment"] = json.dumps({k: v[:25] for k, v in poll.items() if k.startswith("option_")},
                                               ensure_ascii=False)
    try:
        cid = call("POST", f"{uid}/media", params)["id"]
    except RuntimeError as e:
        if audio_id and is_audio_error(e):
            cid, audio_id = retry_with_other_audio(token, uid, job, params, audio_id, e)
        elif poll:
            params.pop("poll_attachment")  # never lose the post because of the poll
            job["poll_error"] = "poll rejected, published without poll"
            cid = call("POST", f"{uid}/media", params)["id"]
        else:
            raise
    for _ in range(60):  # wait for Instagram to process the video (up to ~10 min)
        st = call("GET", cid, {"fields": "status_code,status", "access_token": token})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {cid}: {st}")
        time.sleep(10)
    mid = call("POST", f"{uid}/media_publish", {"creation_id": cid, "access_token": token})["id"]
    info = call("GET", mid, {"fields": "permalink,media_audio_type", "access_token": token})
    return {"media_id": mid, "audio_id": audio_id, **info}


def main():
    token = os.environ.get("IG_TOKEN")
    if not token:
        print("IG_TOKEN not set - skipping"); return
    uid = user_id(token)
    mode = sys.argv[1] if len(sys.argv) > 1 else "publish"
    now = datetime.datetime.now(KST)
    if mode == "check":  # permission test: create a container only (never published, expires in 24h)
        v = "https://raw.githubusercontent.com/ehdtkrhdmdrk-spec/moreseoulmag-assets/9954b587179e8a38655282bfa546b9efca78d5c5/posts/2026-12/20261207-daily-reel/20261207-daily-reel.mp4"
        try:
            r = call("POST", f"{uid}/media", {"media_type": "REELS", "video_url": v, "access_token": token})
            msg = f"OK container {r.get('id')} (not published)"
        except Exception as e:
            msg = f"FAIL {e}"
        open("data/audio/check.txt", "w").write(f"{now.isoformat()} {msg}\n"); print(msg); return
    if mode in ("search", "trending"):
        q = sys.argv[2] if mode == "search" and len(sys.argv) > 2 else None
        res = search(token, uid, q)
        p = f"data/audio/search-{now:%Y%m%d-%H%M}.json"
        json.dump({"query": q, "at": now.isoformat(), "results": res}, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(p); return
    for f in sorted(glob.glob("queue/reels/*.json")):
        job = json.load(open(f, encoding="utf-8"))
        if job.get("result") or job.get("hold"):
            continue
        # §33 (운영자 12/18): 미리보기 보낸 뒤 1시간 넘게 답이 없으면 컨펌 없이 게시
        auto = job.get("auto_approve_at")
        if not job.get("approved") and not (auto and datetime.datetime.fromisoformat(auto) <= now):
            continue
        if datetime.datetime.fromisoformat(job["publish_at"]) > now:
            continue
        try:
            job["result"] = publish_one(token, uid, job)
            job["published_at"] = datetime.datetime.now(KST).isoformat()
        except Exception as e:  # keep the job for retry, record the error
            job["last_error"] = f"{datetime.datetime.now(KST).isoformat()} {e}"
            job["attempts"] = job.get("attempts", 0) + 1
            if job["attempts"] >= 3:
                job["approved"] = False  # stop retrying; Claude reports it
        json.dump(job, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if job.get("result"):
            shutil.move(f, os.path.join("queue/reels/done", os.path.basename(f)))
        print(f, job.get("result") or job.get("last_error"))


if __name__ == "__main__":
    main()

"""Collect free, reusable NON-PERSON photos (products, shops, places, events) for cards and reels.

Sources (no API key): Openverse (CC images from Flickr, Wikimedia, etc.) and Wikimedia Commons.
Input : data/images/requests.json  [{"slug": "oliveyoung-store", "queries": ["Olive Young store Seoul"], "count": 4}]
Output: photos/auto/<slug>-<n>--<source>.jpg  + photos/auto/credits.json (title, author, license, source page)

Rules (PLAYBOOK §19):
- Only non-person subjects. Never put a celebrity or person name in a query.
- Results tagged as people/portrait/face are skipped.
- Only licenses that allow commercial reuse and modification: CC0, Public Domain, CC BY, CC BY-SA.
  Credit line goes on the source slide (author / license).
"""
import json, os, re, sys, urllib.parse, urllib.request

UA = {"User-Agent": "moreseoulmag-image-bot/1.0 (github.com/ehdtkrhdmdrk-spec/moreseoulmag-assets)"}
OUT = "photos/auto"
PEOPLE = re.compile(r"(person|people|portrait|face|woman|women|\bman\b|\bmen\b|girl|boy|selfie|singer|actor|actress|idol|model|crowd|"
                    r"photocall|photo call|red ?carpet|fansign|fan meeting|concert|showcase|kpop|k-pop|member|celebrity|award|premiere|interview)", re.I)
STOP = {"seoul", "korea", "korean", "the", "and", "store", "shop"}


OK_LICENSE = ["cc0", "pdm", "by", "by-sa"]  # commercial reuse + modification allowed


def relevant(q, title, tags=()):
    """The query (minus generic place words) must appear as one phrase in the title or in a single tag."""
    words = [w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 2 and w not in STOP]
    phrase = "".join(words)
    pool = [title or ""] + list(tags)
    return bool(phrase) and any(phrase in re.sub(r"[^a-z0-9]", "", t.lower()) for t in pool)


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return json.load(r)


def openverse(q, n):
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(
        {"q": q, "license": ",".join(OK_LICENSE), "page_size": min(20, n * 4), "mature": "false"})
    out = []
    for r in get_json(url).get("results", []):
        tags = " ".join(t.get("name", "") for t in (r.get("tags") or []))
        tag_list = [t.get("name", "") for t in (r.get("tags") or [])]
        if PEOPLE.search(tags + " " + (r.get("title") or "")) or not relevant(q, r.get("title"), tag_list):
            continue
        if (r.get("width") or 0) < 900:
            continue
        out.append({"url": r["url"], "title": r.get("title"), "author": r.get("creator"),
                    "license": f"CC {r.get('license','').upper()} {r.get('license_version') or ''}".strip(),
                    "page": r.get("foreign_landing_url"), "source": "openverse"})
    return out


def commons(q, n):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"filetype:bitmap {q}",
        "gsrnamespace": 6, "gsrlimit": min(20, n * 4), "prop": "imageinfo",
        "iiprop": "url|extmetadata|size", "iiurlwidth": 1600})
    out = []
    for p in (get_json(url).get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        lic = (md.get("LicenseShortName", {}).get("value") or "").lower()
        if not any(k in lic for k in ("cc0", "public domain", "cc by")) or "nc" in lic or "nd" in lic:
            continue
        cats = (md.get("Categories", {}).get("value") or "") + " " + p.get("title", "")
        if PEOPLE.search(cats) or not relevant(q, p.get("title")) or (ii.get("width") or 0) < 900:
            continue
        author = re.sub("<[^>]+>", "", md.get("Artist", {}).get("value") or "").strip()
        out.append({"url": ii.get("thumburl") or ii.get("url"), "title": p.get("title"), "author": author,
                    "license": md.get("LicenseShortName", {}).get("value"), "page": ii.get("descriptionurl"),
                    "source": "commons"})
    return out


def main():
    reqs = json.load(open("data/images/requests.json"))
    os.makedirs(OUT, exist_ok=True)
    cpath = f"{OUT}/credits.json"
    credits = json.load(open(cpath)) if os.path.exists(cpath) else {}
    for rq in reqs:
        slug, n = rq["slug"], rq.get("count", 4)
        got = 0
        for q in rq["queries"]:
            for finder in (openverse, commons):
                if got >= n:
                    break
                try:
                    cands = finder(q, n)
                except Exception as e:
                    print(f"  {finder.__name__} '{q}': {e}")
                    continue
                for c in cands:
                    if got >= n or c["url"] in {v.get("url") for v in credits.values()}:
                        continue
                    name = f"{slug}-{got + 1}--{c['source']}.jpg"
                    try:
                        with urllib.request.urlopen(urllib.request.Request(c["url"], headers=UA), timeout=60) as r:
                            open(f"{OUT}/{name}", "wb").write(r.read())
                    except Exception as e:
                        print(f"  download fail {c['url']}: {e}")
                        continue
                    credits[name] = {**c, "query": q}
                    got += 1
        print(f"{slug}: {got}/{n}")
    json.dump(credits, open(cpath, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

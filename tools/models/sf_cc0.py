"""List or fetch CC0 Sketchfab models: sf_cc0.py search "query;query" | fetch <uid>... (-> models/sketchfab/<uid>/).

Only CC0 is asked for and the licence is read again from the model itself before a file is kept."""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.expanduser("~/art-library/models/sketchfab")
API = "https://api.sketchfab.com/v3/"


def get(url):
    token = open(os.path.expanduser("~/.config/sketchfab/token")).read().strip()
    req = urllib.request.Request(url, headers={"Authorization": "Token " + token, "User-Agent": "model-fetch"})
    for wait in (0, 20, 60, 120):
        time.sleep(wait)
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
    raise RuntimeError("rate limited")


def search(queries):
    for q in queries.split(";"):
        url = API + "search?" + urllib.parse.urlencode({"type": "models", "q": q, "downloadable": "true",
                                                      "license": "cc0", "sort_by": "-likeCount", "count": 24})
        for r in get(url)["results"]:
            if 12 <= (r.get("faceCount") or 0) <= 40000:
                print(q, r["uid"], r["faceCount"], r["name"][:60], sep="\t", flush=True)
        time.sleep(1)


def fetch(uid):
    info = get(API + "models/" + uid)
    if (info.get("license") or {}).get("slug") != "cc0":
        print("not CC0", uid, (info.get("license") or {}).get("label"))
        return
    url = (get(API + "models/%s/download" % uid).get("glb") or {}).get("url")
    if not url:
        print("no glb", uid)
        return
    data = urllib.request.urlopen(url, timeout=180).read()
    folder = os.path.join(ROOT, uid)
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, "model.glb"), "wb").write(data)
    json.dump({"id": "sf_" + uid, "uid": uid, "name": info["name"], "url": info["viewerUrl"],
               "author": info["user"]["displayName"], "licence": "CC0-1.0",
               "tags": ",".join(t["name"] for t in info.get("tags", [])), "query": "",
               "files": ["sketchfab/%s/model.glb" % uid]}, open(os.path.join(folder, "model.json"), "w"))
    open(os.path.join(folder, ".done"), "w").close()    # the indexer skips a download without it
    print("ok", uid, len(data), info["name"], flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "search":
        search(sys.argv[2])
    else:
        for u in sys.argv[2:]:
            fetch(u)

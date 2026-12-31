import os, sys, re, json, time, asyncio, datetime as dt, subprocess, textwrap, requests, edge_tts

E = os.environ.get
LIVE = E("LIVE") == "true"
FB = "https://graph.facebook.com"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SLOTS = {"history": "a surprising, little-known true story from car history",
         "how": "a surprising true fact about how a car part works or how a car was made",
         "safety": "a driver safety lesson most car owners don't know"}

def load(path, default):
    try:
        with open(path) as f: return json.load(f) if path.endswith(".json") else f.read()
    except FileNotFoundError: return default

def call(method, url, **kw):
    r = requests.request(method, url, timeout=300, **kw)
    if not r.ok: raise RuntimeError(f"{r.status_code} {url.split('?')[0]}: {r.text[:300]}")
    return r.json()

def gemini(model, prompt, search=False):
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    if search: body["tools"] = [{"google_search": {}}]
    else: body["generationConfig"] = {"responseMimeType": "application/json"}
    c = call("POST", f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
             headers={"x-goog-api-key": E("GEMINI_KEY")}, json=body)["candidates"][0]
    text = "".join(p.get("text", "") for p in c["content"]["parts"])
    sites = {g["web"]["title"] for g in c.get("groundingMetadata", {}).get("groundingChunks", []) if "web" in g}
    return text, sites

def write_story(slot, history):
    used = [h["title"] for h in history][-300:]
    facts, sites = gemini(E("RESEARCH_MODEL") or "gemini-2.5-flash-lite",
        f"Search the web. Find {SLOTS[slot]}. No accusations, crimes, politics or living private people. "
        f"Not any of these: {used}. List only facts confirmed by at least two independent websites.", True)
    if len(sites) < 2: raise RuntimeError("Skipped: fewer than two sources")
    text, _ = gemini(E("SCRIPT_MODEL") or "gemini-3.8-flash",
        "Write a 45-60 second vertical video script (110-140 words) using ONLY these facts. "
        "First sentence is a shocking but honest hook. Tell it as a story: tension, turn, payoff. "
        "End with a question to the viewer.\nLessons from past performance:\n" + load("guidance.txt", "none") +
        f"\nFACTS:\n{facts}\nReturn JSON: {{\"title\": str, \"thumb\": \"3-5 words\", \"caption\": str, "
        "\"lines\": [{\"say\": \"one short sentence\", \"footage\": \"2-3 word stock video search\"}]}")
    s = json.loads(text); s["sources"] = sorted(sites)
    return s

def run(*a): subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True)

def seconds(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]))

def draw(name, text, width, size, y, extra=""):
    with open(name, "w") as f: f.write(textwrap.fill(text, width))
    return (f"drawtext=fontfile={FONT}:textfile={name}:expansion=none:fontsize={size}:fontcolor=white:"
            f"borderw=6:bordercolor=black:x=(w-text_w)/2:y={y}{extra}")

def make_video(s):
    parts, total = [], 0
    for i, line in enumerate(s["lines"]):
        asyncio.run(edge_tts.Communicate(line["say"], "en-KE-ChilembaNeural").save(f"a{i}.mp3"))
        dur = seconds(f"a{i}.mp3"); total += dur
        found = []
        for q in (line["footage"], "car driving"):
            found = call("GET", "https://pixabay.com/api/videos/",
                         params={"key": E("PIXABAY_KEY"), "q": q[:100], "per_page": 10, "safesearch": "true"})["hits"]
            if found: break
        sizes = found[(i + int(time.time())) % len(found)]["videos"].values()
        best = min((v for v in sizes if v.get("url")), key=lambda v: abs(v.get("height", 0) - 1080))
        with open(f"c{i}.mp4", "wb") as f: f.write(requests.get(best["url"], timeout=300).content)
        vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30," + draw(f"t{i}.txt", line["say"], 28, 52, "h*0.68")
        if i == 0: vf += "," + draw("thumb.txt", s["thumb"].upper(), 12, 110, "h*0.25", ":enable='lt(t,2)'")
        run("-stream_loop", "-1", "-i", f"c{i}.mp4", "-i", f"a{i}.mp3", "-map", "0:v", "-map", "1:a", "-vf", vf,
            "-t", str(dur), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", f"p{i}.mp4")
        parts.append(f"file 'p{i}.mp4'\n")
    if total > 89: raise RuntimeError("Skipped: over 90 seconds")
    with open("list.txt", "w") as f: f.writelines(parts)
    run("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "-movflags", "+faststart", "video.mp4")
    return total

def facebook(s, caption):
    url, token = f"{FB}/{E('FB_PAGE_ID')}/video_reels", E("FB_TOKEN")
    a = call("POST", url, data={"upload_phase": "start", "access_token": token})
    with open("video.mp4", "rb") as f:
        call("POST", a["upload_url"], data=f.read(), headers={"Authorization": f"OAuth {token}", "offset": "0",
             "file_size": str(os.path.getsize("video.mp4"))})
    call("POST", url, data={"upload_phase": "finish", "video_id": a["video_id"], "video_state": "PUBLISHED",
                            "description": caption, "access_token": token})
    return a["video_id"]

def instagram(s, caption):
    base, token = f"{FB}/{E('IG_USER_ID')}", E("FB_TOKEN")
    c = call("POST", f"{base}/media", data={"media_type": "REELS", "upload_type": "resumable",
             "caption": caption, "thumb_offset": "500", "access_token": token})
    with open("video.mp4", "rb") as f:
        call("POST", c["uri"], data=f.read(), headers={"Authorization": f"OAuth {token}", "offset": "0",
             "file_size": str(os.path.getsize("video.mp4"))})
    for _ in range(40):
        st = call("GET", f"{FB}/{c['id']}", params={"fields": "status_code", "access_token": token})["status_code"]
        if st == "FINISHED": break
        if st == "ERROR": raise RuntimeError("Instagram processing failed")
        time.sleep(15)
    return call("POST", f"{base}/media_publish", data={"creation_id": c["id"], "access_token": token})["id"]

def yt():
    from googleapiclient.discovery import build
    from google.oauth2.credentials import Credentials
    return build("youtube", "v3", credentials=Credentials(None, refresh_token=E("YT_REFRESH_TOKEN"),
        client_id=E("YT_CLIENT_ID"), client_secret=E("YT_CLIENT_SECRET"), token_uri="https://oauth2.googleapis.com/token"))

def youtube(s, caption):
    return yt().videos().insert(part="snippet,status", media_body="video.mp4", body={
        "snippet": {"title": s["title"][:100], "description": caption, "categoryId": "2"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}).execute()["id"]

def post(slot):
    history = load("history.json", [])
    s = write_story(slot, history)
    length = make_video(s)
    caption = s["caption"] + "\n\nSources: " + ", ".join(s["sources"][:3]) + "\nStay safe."
    print(json.dumps(s, indent=2))
    if not LIVE: return print("TEST MODE: nothing posted")
    item = {"title": s["title"], "hook": s["lines"][0]["say"], "slot": slot, "length": length,
            "date": dt.date.today().isoformat(), "ids": {}}
    targets = {"fb": facebook, "ig": instagram}
    if E("YT_REFRESH_TOKEN"): targets["yt"] = youtube
    errors = []
    for name, fn in targets.items():
        try: item["ids"][name] = fn(s, caption)
        except Exception as e: errors.append(f"{name}: {e}")
    with open("history.json", "w") as f: json.dump(history + [item], f, indent=1)
    if errors: sys.exit("\n".join(errors))

def stats(item):
    out, token = {}, E("FB_TOKEN")
    for name, vid in item["ids"].items():
        try:
            if name == "yt":
                out[name] = yt().videos().list(part="statistics", id=vid).execute()["items"][0]["statistics"]
                continue
            path = f"{vid}/insights" if name == "ig" else f"{vid}/video_insights"
            params = {"access_token": token}
            if name == "ig": params["metric"] = "views,shares,ig_reels_avg_watch_time"
            out[name] = {m["name"]: m["values"][0]["value"] for m in call("GET", f"{FB}/{path}", params=params)["data"]}
        except Exception as e: print(name, vid, e)
    return out

def review():
    since = (dt.date.today() - dt.timedelta(days=16)).isoformat()
    until = (dt.date.today() - dt.timedelta(days=2)).isoformat()
    rows = [{**h, "stats": stats(h)} for h in load("history.json", []) if since <= h["date"] <= until]
    rows = [r for r in rows if r["stats"]]
    if len(rows) < 10: sys.exit("Not enough data to review")
    text, _ = gemini(E("SCRIPT_MODEL") or "gemini-3.8-flash",
        "Rank these videos by average watch time relative to length, then shares. Compare the top 20% with the "
        "bottom 20% on hook, topic and length. Keep advice on accuracy unchanged and keep trying new ideas. "
        'Return JSON {"guidance": "under 150 words"}.\n' + json.dumps(rows))
    with open("guidance.txt", "w") as f: f.write(json.loads(text)["guidance"])

if __name__ == "__main__":
    review() if sys.argv[1] == "review" else post(sys.argv[1])

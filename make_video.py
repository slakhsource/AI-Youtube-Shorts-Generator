import os
import sys
import json
import time
import base64
import asyncio
import subprocess
import requests
import edge_tts

NICHES = {
    "finance": {
        "label": "Money Mechanics",
        "voice": "en-US-AndrewNeural",
        "style_hint": "modern financial district, crisp editorial photography, clean architectural and workspace visuals, high contrast, no text, no watermarks, vertical 9:16",
        "default_topic": "Why most people lose money on everyday bank fees and interest gaps",
        "tags": "#PersonalFinance #MoneyTips #WealthBuilding",
    },
    "business": {
        "label": "Trade & Economics",
        "voice": "en-US-ChristopherNeural",
        "style_hint": "global shipping port, industrial logistics, modern trading floor, sharp documentary photography, clean composition, no text, no watermarks, vertical 9:16",
        "default_topic": "How hidden supply chain bottlenecks quietly raise everyday prices",
        "tags": "#Business #Economics #GlobalTrade",
    },
    "tech": {
        "label": "AI & Tech Shifts",
        "voice": "en-US-EricNeural",
        "style_hint": "sleek hardware, server racks, modern engineering lab, clean lighting, sharp editorial photography, no text, no watermarks, vertical 9:16",
        "default_topic": "Why running local AI models is changing how small teams work",
        "tags": "#AI #TechTrends #Productivity",
    },
    "realestate": {
        "label": "High-Ticket Assets",
        "voice": "en-US-GuyNeural",
        "style_hint": "luxury modern architecture, skyline view, minimalist interior design, natural daylight, editorial real estate photography, no text, no watermarks, vertical 9:16",
        "default_topic": "What high-end property buyers look for before signing a deal",
        "tags": "#RealEstate #Architecture #Investing",
    },
}

raw_niche = sys.argv[1].strip().lower() if len(sys.argv) > 1 and sys.argv[1].strip() else "finance"
NICHE_KEY = raw_niche if raw_niche in NICHES else "finance"
NICHE_CFG = NICHES[NICHE_KEY]

TOPIC = sys.argv[2].strip() if len(sys.argv) > 2 and sys.argv[2].strip() else NICHE_CFG["default_topic"]
PRIVACY_STATUS = sys.argv[3].strip().lower() if len(sys.argv) > 3 and sys.argv[3].strip() in {"private", "unlisted", "public"} else "unlisted"

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
CF_ACCOUNT = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
CF_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
TAVILY_KEY = os.environ.get("TAVILY_API_KEY", "").strip()
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
UNSPLASH_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
FREESOUND_KEY = os.environ.get("FREESOUND_API_KEY", "").strip()

YT_CLIENT_ID = os.environ.get("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.environ.get("YT_REFRESH_TOKEN", "").strip()

os.makedirs("build", exist_ok=True)
os.makedirs("output", exist_ok=True)


def fetch_facts(query):
    if TAVILY_KEY:
        try:
            r = requests.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {TAVILY_KEY}", "Content-Type": "application/json"},
                json={"query": query, "search_depth": "basic", "max_results": 3, "include_answer": True},
                timeout=25,
            )
            if r.status_code == 200:
                data = r.json()
                parts = [data.get("answer", "")] + [item.get("content", "")[:280] for item in data.get("results", [])]
                joined = "\n".join(x for x in parts if x).strip()
                if joined:
                    return joined
        except Exception as e:
            print("Tavily skipped:", e)
    return ""


def default_plan(facts):
    fact_lead = facts.split(".")[0].strip() if facts else ""
    line2 = fact_lead[:115] if len(fact_lead) > 20 else "Small structural trade-offs explain why outcomes differ sharply."
    return {
        "title": TOPIC[:58],
        "description": f"{TOPIC}. {NICHE_CFG['tags']} #Shorts",
        "music_mood": "clean corporate ambient",
        "scenes": [
            {"mode": "broll", "art_prompt": TOPIC, "search_query": f"{NICHE_KEY} city", "narration": f"Most people miss the real cost behind {TOPIC.lower()}."},
            {"mode": "archive", "art_prompt": TOPIC, "search_query": f"{NICHE_KEY} workspace", "narration": line2},
            {"mode": "broll", "art_prompt": TOPIC, "search_query": "modern building", "narration": "Incentives and margins shape what happens long before you see the price."},
            {"mode": "diagram", "art_prompt": TOPIC, "search_query": "data analysis", "narration": "Comparing the actual numbers exposes where value leaks out."},
            {"mode": "broll", "art_prompt": TOPIC, "search_query": "city skyline", "narration": "Once you spot that mechanic, you make sharper decisions."},
        ],
    }


def parse_plan(raw_text, facts):
    if raw_text:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = "\n".join(ln for ln in cleaned.splitlines() if not ln.strip().startswith("```")).strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                obj = json.loads(cleaned[start : end + 1])
                if isinstance(obj, dict) and isinstance(obj.get("scenes"), list) and obj["scenes"]:
                    return obj
            except Exception:
                pass
    return default_plan(facts)


def build_plan(facts):
    prompt = (
        f"Create a high-CTR 5-scene vertical explainer JSON for niche '{NICHE_CFG['label']}' on topic: '{TOPIC}'.\n"
        f"Facts:\n{facts}\n"
        "Rules: Scene 1 must open with a sharp curiosity gap, cost contrast, or common mistake. "
        "Keep each narration 9-14 words, punchy and spoken-friendly. "
        "Use simple 2-word visual search_query values that match stock video/photos.\n"
        "Return ONLY valid JSON with keys: title, description, music_mood, scenes "
        "(list of 5 objects with keys: mode in ['broll','archive','diagram'], art_prompt, search_query, narration)."
    )

    if GEMINI_KEY:
        for model_name in ["gemini-2.0-flash", "gemini-1.5-flash"]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_KEY}",
                    json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                    timeout=35,
                )
                if r.status_code == 200:
                    txt = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                    return parse_plan(txt, facts)
            except Exception as e:
                print(f"Gemini {model_name} skipped:", e)

    if GROQ_KEY:
        for g_model in ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                    json={"model": g_model, "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}},
                    timeout=35,
                )
                if r.status_code == 200:
                    txt = r.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                    return parse_plan(txt, facts)
            except Exception as e:
                print(f"Groq {g_model} skipped:", e)

    return default_plan(facts)


def speak_line(text, wav_path):
    mp3_path = wav_path + ".mp3"
    try:
        asyncio.run(edge_tts.Communicate(text, NICHE_CFG["voice"], rate="+5%").save(mp3_path))
        if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 0:
            subprocess.run(["ffmpeg", "-y", "-i", mp3_path, "-ar", "24000", "-ac", "1", wav_path], check=True)
            return
    except Exception as e:
        print("TTS fallback:", e)
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "4", wav_path], check=True)


def probe_sec(path):
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
            timeout=15,
        ).decode().strip()
        val = float(out)
        return val if val > 0.5 else 4.0
    except Exception:
        return 4.0


def fetch_cf_art(subject, out_img, seed):
    if not (CF_ACCOUNT and CF_TOKEN):
        return False
    try:
        r = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/ai/run/@cf/black-forest-labs/flux-1-schnell",
            headers={"Authorization": f"Bearer {CF_TOKEN}", "Content-Type": "application/json"},
            json={"prompt": f"{subject}, {NICHE_CFG['style_hint']}", "steps": 4, "seed": seed},
            timeout=50,
        )
        if r.status_code == 200:
            b64 = r.json().get("result", {}).get("image")
            if b64:
                with open(out_img, "wb") as f:
                    f.write(base64.b64decode(b64))
                return os.path.exists(out_img) and os.path.getsize(out_img) > 1000
    except Exception as e:
        print("CF art skipped:", e)
    return False


def fetch_pixabay_clip(query, out_mp4):
    if not PIXABAY_KEY:
        return False
    try:
        r = requests.get("https://pixabay.com/api/videos/", params={"key": PIXABAY_KEY, "q": query, "per_page": 3}, timeout=20)
        if r.status_code == 200:
            hits = r.json().get("hits", [])
            if hits:
                url = hits[0].get("videos", {}).get("medium", {}).get("url")
                if url:
                    vid = requests.get(url, timeout=40)
                    if vid.status_code == 200 and len(vid.content) > 10000:
                        with open(out_mp4, "wb") as f:
                            f.write(vid.content)
                        return True
    except Exception as e:
        print("Pixabay skipped:", e)
    return False


def fetch_photo(query, out_img):
    if UNSPLASH_KEY:
        try:
            r = requests.get(
                "https://api.unsplash.com/search/photos",
                params={"query": query, "per_page": 3, "orientation": "portrait"},
                headers={"Authorization": f"Client-ID {UNSPLASH_KEY}"},
                timeout=20,
            )
            if r.status_code == 200:
                results = r.json().get("results", [])
                if results:
                    url = results[0].get("urls", {}).get("regular")
                    if url:
                        img = requests.get(url, timeout=25)
                        if img.status_code == 200 and len(img.content) > 10000:
                            with open(out_img, "wb") as f:
                                f.write(img.content)
                            return True
        except Exception as e:
            print("Unsplash skipped:", e)

    try:
        r = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query, "page_size": 3, "license_type": "commercial"},
            headers={"User-Agent": "MultiNicheShortsBot/1.0"},
            timeout=20,
        )
        if r.status_code == 200:
            results = r.json().get("results", [])
            if results and results[0].get("url"):
                img = requests.get(results[0]["url"], timeout=25)
                if img.status_code == 200 and len(img.content) > 10000:
                    with open(out_img, "wb") as f:
                        f.write(img.content)
                    return True
    except Exception as e:
        print("Openverse skipped:", e)
    return False


def srt_stamp(sec):
    ms = int((sec - int(sec)) * 1000)
    s = int(sec)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d},{ms:03d}"


def upload_to_youtube(video_path, title_text, desc_text):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        print("YouTube upload skipped: YT_* secrets not configured.")
        return
    try:
        tok = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": YT_CLIENT_ID,
                "client_secret": YT_CLIENT_SECRET,
                "refresh_token": YT_REFRESH_TOKEN,
                "grant_type": "refresh_token",
            },
            timeout=20,
        )
        tok.raise_for_status()
        access_token = tok.json()["access_token"]

        metadata = {
            "snippet": {
                "title": title_text[:95],
                "description": desc_text[:4900],
                "categoryId": "27",
            },
            "status": {
                "privacyStatus": PRIVACY_STATUS,
                "selfDeclaredMadeForKids": False,
            },
        }
        init_res = requests.post(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": "video/mp4",
                "X-Upload-Content-Length": str(os.path.getsize(video_path)),
            },
            json=metadata,
            timeout=20,
        )
        init_res.raise_for_status()
        upload_url = init_res.headers["Location"]

        with open(video_path, "rb") as vf:
            up_res = requests.put(
                upload_url,
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "video/mp4"},
                data=vf,
                timeout=120,
            )
        up_res.raise_for_status()
        print("Uploaded to YouTube ID:", up_res.json().get("id"), "status:", PRIVACY_STATUS)
    except Exception as e:
        print("YouTube upload warning:", e)


facts = fetch_facts(TOPIC)
plan = build_plan(facts)

list_lines = []
srt_blocks = []
elapsed = 0.0

for idx, scene in enumerate(plan["scenes"]):
    line = str(scene.get("narration", TOPIC)).strip() or TOPIC
    wav_file = f"build/voice_{idx}.wav"
    speak_line(line, wav_file)
    dur = probe_sec(wav_file)
    frames = max(int(dur * 30), 30)
    out_scene = f"build/scene_{idx}.mp4"
    mode = scene.get("mode", "broll")
    query = str(scene.get("search_query", TOPIC)).strip() or TOPIC
    art_subj = str(scene.get("art_prompt", TOPIC)).strip() or TOPIC

    made = False
    if mode == "broll":
        raw_clip = f"build/raw_{idx}.mp4"
        if fetch_pixabay_clip(query, raw_clip):
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-stream_loop", "-1", "-i", raw_clip, "-i", wav_file,
                        "-t", f"{dur:.3f}",
                        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", out_scene,
                    ],
                    check=True,
                )
                made = os.path.exists(out_scene) and os.path.getsize(out_scene) > 0
            except Exception as e:
                print("B-roll render skipped:", e)

    if not made:
        img_file = f"build/img_{idx}.jpg"
        has_img = fetch_photo(query, img_file) or fetch_cf_art(art_subj, img_file, 600 + idx)
        if has_img:
            z_expr = "min(zoom+0.0005,1.08)" if idx % 2 == 0 else "max(1.08-0.0005*on,1.0)"
            vf_str = f"scale=1200:2133:force_original_aspect_ratio=increase,crop=1200:2133,zoompan=z='{z_expr}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30"
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loop", "1", "-i", img_file, "-i", wav_file,
                        "-t", f"{dur:.3f}", "-vf", vf_str,
                        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", out_scene,
                    ],
                    check=True,
                )
                made = os.path.exists(out_scene) and os.path.getsize(out_scene) > 0
            except Exception as e:
                print("Image scene render skipped:", e)

    if not made:
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#111827:s=1080x1920:r=30",
                "-i", wav_file, "-t", f"{dur:.3f}",
                "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", out_scene,
            ],
            check=True,
        )

    srt_blocks.append(f"{idx + 1}\n{srt_stamp(elapsed)} --> {srt_stamp(elapsed + dur)}\n{line.upper()}\n\n")
    elapsed += dur
    list_lines.append(f"file 'scene_{idx}.mp4'\n")
    time.sleep(0.2)

with open("build/list.txt", "w", encoding="utf-8") as f:
    f.writelines(list_lines)

srt_file = "build/captions.srt"
with open(srt_file, "w", encoding="utf-8") as f:
    f.writelines(srt_blocks)

stitched_file = "build/stitched.mp4"
subprocess.run(
    [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "build/list.txt",
        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", stitched_file,
    ],
    check=True,
)

bg_file = "build/bg.mp3"
has_bg = False
if FREESOUND_KEY:
    try:
        r = requests.get(
            "https://freesound.org/apiv2/search/text/",
            params={"query": f"{plan.get('music_mood', 'ambient')} underscore", "filter": "duration:[30 TO 180]", "fields": "previews", "token": FREESOUND_KEY},
            timeout=20,
        )
        if r.status_code == 200 and r.json().get("results"):
            url = r.json()["results"][0].get("previews", {}).get("preview-hq-mp3")
            if url:
                aud = requests.get(url, timeout=30)
                if aud.status_code == 200 and len(aud.content) > 5000:
                    with open(bg_file, "wb") as f:
                        f.write(aud.content)
                    has_bg = True
    except Exception as e:
        print("Music skipped:", e)

final_video = "output/final_episode.mp4"
sub_cmd = f"subtitles={srt_file}:force_style='FontName=DejaVu Sans,FontSize=15,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=260'"

try:
    if has_bg:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", stitched_file, "-stream_loop", "-1", "-i", bg_file,
                "-filter_complex", f"[0:v]{sub_cmd}[v];[1:a]volume=-25dB[bg];[0:a][bg]amix=inputs=2:duration=first[a]",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", final_video,
            ],
            check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", stitched_file, "-vf", sub_cmd,
                "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                "-c:a", "copy", final_video,
            ],
            check=True,
        )
except Exception as e:
    print("Subtitle/mix fallback:", e)
    subprocess.run(["cp", stitched_file, final_video], check=True)

thumb_file = "output/thumbnail.jpg"
if not fetch_cf_art(f"{TOPIC}, editorial cover photo", thumb_file, 999):
    subprocess.run(["ffmpeg", "-y", "-i", final_video, "-ss", "00:00:01", "-vframes", "1", thumb_file], check=True)

title_out = str(plan.get("title", TOPIC))[:60]
desc_out = str(plan.get("description", f"{TOPIC} {NICHE_CFG['tags']}"))
with open("output/metadata.txt", "w", encoding="utf-8") as f:
    f.write(f"NICHE:\n{NICHE_CFG['label']}\n\nTITLE:\n{title_out}\n\nDESCRIPTION:\n{desc_out}\n\nSOURCES & FACTS:\n{facts[:600]}\n")

upload_to_youtube(final_video, title_out, desc_out)

print("OUTPUT FILES:", os.listdir("output"))
print("DONE:", title_out)

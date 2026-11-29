import os
import sys
import json
import time
import base64
import asyncio
import subprocess
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont

NICHES = {
    "finance": {
        "label": "Money Mechanics",
        "voice": "en-US-AndrewNeural",
        "style_hint": "editorial documentary photography, sharp focus, balanced lighting, realistic money and banking scenes, no text, no watermarks, vertical 9:16",
        "default_topic": "Why your savings account quietly loses buying power every year",
        "tags": "#PersonalFinance #MoneyMechanics #WealthBuilding",
    },
    "business": {
        "label": "Trade & Economics",
        "voice": "en-US-ChristopherNeural",
        "style_hint": "documentary photography of shipping ports, cargo terminals, factories, and trade logistics, sharp detail, natural light, no text, no watermarks, vertical 9:16",
        "default_topic": "How hidden supply chain bottlenecks quietly raise everyday prices",
        "tags": "#Business #Economics #GlobalTrade",
    },
    "tech": {
        "label": "AI & Tech Shifts",
        "voice": "en-US-EricNeural",
        "style_hint": "editorial hardware photography, server infrastructure, engineering workstations, crisp focus, studio lighting, no text, no watermarks, vertical 9:16",
        "default_topic": "Why running local AI models is changing how small teams work",
        "tags": "#AI #TechTrends #SoftwareEngineering",
    },
    "realestate": {
        "label": "High-Ticket Assets",
        "voice": "en-US-GuyNeural",
        "style_hint": "architectural photography of modern residential buildings, skylines, and interior spaces, clean geometry, natural light, no text, no watermarks, vertical 9:16",
        "default_topic": "What high-end property buyers look for before signing a deal",
        "tags": "#RealEstate #Architecture #PropertyInvesting",
    },
}

raw_niche = sys.argv[1].strip().lower() if len(sys.argv) > 1 and sys.argv[1].strip() else "finance"
NICHE_KEY = raw_niche if raw_niche in NICHES else "finance"
NICHE_CFG = dict(NICHES[NICHE_KEY])

TOPIC = sys.argv[2].strip() if len(sys.argv) > 2 and sys.argv[2].strip() else NICHE_CFG["default_topic"]
PRIVACY_STATUS = (
    sys.argv[3].strip().lower()
    if len(sys.argv) > 3 and sys.argv[3].strip() in {"private", "unlisted", "public"}
    else "unlisted"
)

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
CF_ACCOUNT = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
CF_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
TAVILY_KEY = os.environ.get("TAVILY_API_KEY", "").strip()
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
PEXELS_KEY = os.environ.get("PEXELS_API_KEY", "").strip()
UNSPLASH_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
FREESOUND_KEY = os.environ.get("FREESOUND_API_KEY", "").strip()

YT_CLIENT_ID = os.environ.get("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.environ.get("YT_REFRESH_TOKEN", "").strip()

CFG = {
    "voice": NICHE_CFG["voice"],
    "voice_rate": "-5%",
    "scenes_count": 5,
    "music_volume_db": -26,
    "caption_font_size": 44,
    "caption_y_center": 1340,
}

if os.path.exists("series_config.json"):
    try:
        with open("series_config.json", "r", encoding="utf-8") as f:
            loaded = json.load(f)
            if isinstance(loaded, dict):
                CFG.update(loaded)
                if isinstance(loaded.get("niches"), dict) and isinstance(loaded["niches"].get(NICHE_KEY), dict):
                    NICHE_CFG.update(loaded["niches"][NICHE_KEY])
    except Exception as e:
        print("Config warning:", e)

os.makedirs("build", exist_ok=True)
os.makedirs("output", exist_ok=True)


def find_font(bold=True):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "C:\\Windows\\Fonts\\arialbd.ttf",
    ]
    for p in paths:
        if os.path.exists(p):
            return p
    return None


FONT_PATH = find_font(bold=True)


def fetch_facts(query):
    if TAVILY_KEY:
        try:
            r = requests.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {TAVILY_KEY}", "Content-Type": "application/json"},
                json={"query": query, "search_depth": "advanced", "max_results": 4, "include_answer": True},
                timeout=25,
            )
            if r.status_code == 200:
                data = r.json()
                parts = [data.get("answer", "")] + [item.get("content", "")[:320] for item in data.get("results", [])]
                joined = "\n".join(x for x in parts if x).strip()
                if joined:
                    return joined
        except Exception as e:
            print("Tavily warning:", e)
    return ""


def fallback_plan(facts):
    sentences = [s.strip() for s in facts.split(".") if len(s.strip()) > 35] if facts else []
    s1 = sentences[0][:120] if len(sentences) > 0 else "When yield lags inflation, cash balances hold steady while real purchasing power drops."
    s2 = sentences[1][:120] if len(sentences) > 1 else "Fees, spreads, and compounding gaps widen the cost of standing still over time."
    return {
        "title": TOPIC[:58],
        "description": f"{TOPIC} — key mechanics, trade-offs, and practical takeaways. {NICHE_CFG['tags']} #Shorts",
        "music_mood": "minimalist documentary ambient",
        "scenes": [
            {
                "mode": "intro_cover",
                "art_prompt": f"high-impact editorial visual showing the core tension of {TOPIC}",
                "search_query": f"{NICHE_KEY} finance",
                "narration": f"Here is why {TOPIC.lower()} quietly erodes value when left unchecked.",
            },
            {
                "mode": "photo",
                "art_prompt": TOPIC,
                "search_query": "money savings wallet",
                "narration": s1,
            },
            {
                "mode": "broll",
                "art_prompt": TOPIC,
                "search_query": "financial district",
                "narration": s2,
            },
            {
                "mode": "photo",
                "art_prompt": TOPIC,
                "search_query": "data analysis desk",
                "narration": "A two or three percent annual gap looks minor at first, then compounds sharply.",
            },
            {
                "mode": "broll",
                "art_prompt": TOPIC,
                "search_query": "city skyline",
                "narration": "Measure real net return after costs and separate short-term cash from growth capital.",
            },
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
                if isinstance(obj, dict) and isinstance(obj.get("scenes"), list) and len(obj["scenes"]) >= 3:
                    obj["scenes"][0]["mode"] = "intro_cover"
                    return obj
            except Exception:
                pass
    return fallback_plan(facts)


def build_plan(facts):
    count = int(CFG.get("scenes_count", 5))
    prompt = (
        f"Write a high-retention, specific {count}-scene vertical Short JSON for niche '{NICHE_CFG['label']}' "
        f"on topic: '{TOPIC}'.\n"
        f"Facts:\n{facts}\n\n"
        "Requirements:\n"
        "- No fluff or generic filler. Every scene gives a specific mechanism, contrast, number, or actionable takeaway.\n"
        "- Scene 1 ('intro_cover') hooks with a concrete cost, trap, or contrast.\n"
        "- Each narration has 11-17 words for natural pacing.\n"
        "- Each search_query is 2-3 concrete words suited to high-res stock video/photos.\n"
        "Return ONLY valid JSON with keys: title, description, music_mood, scenes "
        "(list of objects with keys: mode in ['intro_cover','photo','broll'], art_prompt, search_query, narration)."
    )

    if GEMINI_KEY:
        for model_name in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]:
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
                print(f"Gemini {model_name} warning:", e)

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
                print(f"Groq {g_model} warning:", e)

    return fallback_plan(facts)


def speak_line(text, wav_path):
    voice = CFG.get("voice") or NICHE_CFG["voice"]
    rate = CFG.get("voice_rate", "-5%")
    mp3_path = wav_path + ".mp3"
    try:
        asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(mp3_path))
        if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 0:
            subprocess.run(["ffmpeg", "-y", "-i", mp3_path, "-ar", "24000", "-ac", "1", wav_path], check=True)
            return
    except Exception as e:
        print("TTS warning:", e)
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


def valid_image_file(path, min_w=640, min_h=640):
    if not os.path.exists(path) or os.path.getsize(path) < 35000:
        return False
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            w, h = im.size
            return w >= min_w and h >= min_h
    except Exception:
        return False


def normalize_vertical_image(src_path, dst_path):
    with Image.open(src_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        target_ratio = 1080 / 1920
        cur_ratio = w / h
        if cur_ratio > target_ratio:
            new_w = int(h * target_ratio)
            left = max(0, (w - new_w) // 2)
            im = im.crop((left, 0, left + new_w, h))
        else:
            new_h = int(w / target_ratio)
            top = max(0, int((h - new_h) * 0.25))
            im = im.crop((0, top, w, top + new_h))
        im = im.resize((1080, 1920), Image.Resampling.LANCZOS)
        im.save(dst_path, "JPEG", quality=92)


def fetch_cf_art(subject, out_img, seed):
    if not (CF_ACCOUNT and CF_TOKEN):
        return False
    raw_tmp = out_img + ".raw.jpg"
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
                with open(raw_tmp, "wb") as f:
                    f.write(base64.b64decode(b64))
                if valid_image_file(raw_tmp, 512, 512):
                    normalize_vertical_image(raw_tmp, out_img)
                    return valid_image_file(out_img, 1000, 1800)
    except Exception as e:
        print("Cloudflare image warning:", e)
    finally:
        if os.path.exists(raw_tmp):
            os.remove(raw_tmp)
    return False


def fetch_highres_photo(query, out_img):
    raw_tmp = out_img + ".raw.jpg"
    try:
        if PEXELS_KEY:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": query, "per_page": 4, "orientation": "portrait"},
                headers={"Authorization": PEXELS_KEY},
                timeout=20,
            )
            if r.status_code == 200:
                for p in r.json().get("photos", []):
                    url = p.get("src", {}).get("large2x") or p.get("src", {}).get("large")
                    if url:
                        img = requests.get(url, timeout=25)
                        if img.status_code == 200:
                            with open(raw_tmp, "wb") as f:
                                f.write(img.content)
                            if valid_image_file(raw_tmp, 700, 700):
                                normalize_vertical_image(raw_tmp, out_img)
                                return True

        if UNSPLASH_KEY:
            r = requests.get(
                "https://api.unsplash.com/search/photos",
                params={"query": query, "per_page": 4, "orientation": "portrait"},
                headers={"Authorization": f"Client-ID {UNSPLASH_KEY}"},
                timeout=20,
            )
            if r.status_code == 200:
                for item in r.json().get("results", []):
                    url = item.get("urls", {}).get("regular")
                    if url:
                        img = requests.get(url, timeout=25)
                        if img.status_code == 200:
                            with open(raw_tmp, "wb") as f:
                                f.write(img.content)
                            if valid_image_file(raw_tmp, 700, 700):
                                normalize_vertical_image(raw_tmp, out_img)
                                return True
    except Exception as e:
        print("Photo warning:", e)
    finally:
        if os.path.exists(raw_tmp):
            os.remove(raw_tmp)
    return False


def fetch_pixabay_clip(query, out_mp4):
    if not PIXABAY_KEY:
        return False
    try:
        r = requests.get("https://pixabay.com/api/videos/", params={"key": PIXABAY_KEY, "q": query, "per_page": 4}, timeout=20)
        if r.status_code == 200:
            for h in r.json().get("hits", []):
                vids = h.get("videos", {})
                url = vids.get("large", {}).get("url") or vids.get("medium", {}).get("url")
                if url:
                    vid = requests.get(url, timeout=40)
                    if vid.status_code == 200 and len(vid.content) > 250000:
                        with open(out_mp4, "wb") as f:
                            f.write(vid.content)
                        return True
    except Exception as e:
        print("Pixabay warning:", e)
    return False


def render_caption_png(text, out_png):
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font_size = int(CFG.get("caption_font_size", 44))
    font = ImageFont.truetype(FONT_PATH, font_size) if FONT_PATH else ImageFont.load_default()

    words = text.strip().split()
    lines = []
    cur = []
    max_width = 920
    for w in words:
        trial = " ".join(cur + [w])
        bbox = draw.textbbox((0, 0), trial, font=font)
        if (bbox[2] - bbox[0]) <= max_width or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
        if len(lines) == 3:
            break
    if cur and len(lines) < 3:
        lines.append(" ".join(cur))

    line_widths = []
    line_heights = []
    for ln in lines:
        b = draw.textbbox((0, 0), ln, font=font)
        line_widths.append(b[2] - b[0])
        line_heights.append(b[3] - b[1])

    gap = 12
    total_h = sum(line_heights) + gap * max(0, len(lines) - 1)
    y_center = int(CFG.get("caption_y_center", 1340))
    y_start = y_center - (total_h // 2)

    for idx_l, ln in enumerate(lines):
        w_l = line_widths[idx_l]
        h_l = line_heights[idx_l]
        x_l = (1080 - w_l) // 2
        y_l = y_start + sum(line_heights[:idx_l]) + gap * idx_l

        draw.rounded_rectangle(
            [x_l - 20, y_l - 8, x_l + w_l + 20, y_l + h_l + 8],
            radius=14,
            fill=(10, 14, 22, 180),
        )
        for ox in (-3, 0, 3):
            for oy in (-3, 0, 3):
                if ox != 0 or oy != 0:
                    draw.text((x_l + ox, y_l + oy), ln, font=font, fill=(0, 0, 0, 240))
        draw.text((x_l, y_l), ln, font=font, fill=(255, 255, 255, 255))

    img.save(out_png, "PNG")


def srt_stamp(sec):
    ms = int((sec - int(sec)) * 1000)
    s = int(sec)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d},{ms:03d}"


def upload_to_youtube(video_path, title_text, desc_text):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        print("YouTube upload skipped: YT_* secrets not set.")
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

intro_img = "build/intro_cover.jpg"
has_intro_img = (
    fetch_cf_art(f"{TOPIC}, clear visual concept hook", intro_img, 101)
    or fetch_highres_photo(plan["scenes"][0].get("search_query", TOPIC), intro_img)
    or fetch_highres_photo(TOPIC, intro_img)
)

list_lines = []
srt_blocks = []
elapsed = 0.0

for idx, scene in enumerate(plan["scenes"]):
    line = str(scene.get("narration", TOPIC)).strip() or TOPIC
    wav_file = f"build/voice_{idx}.wav"
    speak_line(line, wav_file)
    dur = probe_sec(wav_file)
    frames = max(int(dur * 30), 30)

    cap_png = f"build/cap_{idx}.png"
    render_caption_png(line, cap_png)

    raw_scene = f"build/raw_scene_{idx}.mp4"
    captioned_scene = f"build/scene_{idx}.mp4"
    mode = scene.get("mode", "photo")
    query = str(scene.get("search_query", TOPIC)).strip() or TOPIC
    art_subj = str(scene.get("art_prompt", TOPIC)).strip() or TOPIC

    made = False
    if mode == "intro_cover" and has_intro_img:
        vf_str = f"scale=1160:2062,zoompan=z='min(zoom+0.0004,1.06)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30"
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loop", "1", "-i", intro_img, "-i", wav_file,
                    "-t", f"{dur:.3f}", "-vf", vf_str,
                    "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", raw_scene,
                ],
                check=True,
            )
            made = os.path.exists(raw_scene) and os.path.getsize(raw_scene) > 0
        except Exception as e:
            print("Intro render warning:", e)

    if not made and mode == "broll":
        raw_clip = f"build/raw_clip_{idx}.mp4"
        if fetch_pixabay_clip(query, raw_clip):
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-stream_loop", "-1", "-i", raw_clip, "-i", wav_file,
                        "-t", f"{dur:.3f}",
                        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", raw_scene,
                    ],
                    check=True,
                )
                made = os.path.exists(raw_scene) and os.path.getsize(raw_scene) > 0
            except Exception as e:
                print("B-roll render warning:", e)

    if not made:
        img_file = f"build/img_{idx}.jpg"
        got_img = (
            fetch_highres_photo(query, img_file)
            or fetch_highres_photo(TOPIC, img_file)
            or fetch_cf_art(art_subj, img_file, 600 + idx)
        )
        if not got_img and has_intro_img:
            subprocess.run(["cp", intro_img, img_file], check=True)
            got_img = True

        if got_img:
            z_expr = "min(zoom+0.0004,1.06)" if idx % 2 == 0 else "max(1.06-0.0004*on,1.0)"
            vf_str = f"scale=1160:2062,zoompan=z='{z_expr}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30"
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loop", "1", "-i", img_file, "-i", wav_file,
                        "-t", f"{dur:.3f}", "-vf", vf_str,
                        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-shortest", raw_scene,
                    ],
                    check=True,
                )
                made = os.path.exists(raw_scene) and os.path.getsize(raw_scene) > 0
            except Exception as e:
                print("Image scene render warning:", e)

    if not made:
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#18202C:s=1080x1920:r=30",
                "-i", wav_file, "-t", f"{dur:.3f}",
                "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", raw_scene,
            ],
            check=True,
        )

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", raw_scene, "-i", cap_png,
            "-filter_complex", "[0:v][1:v]overlay=0:0:shortest=1[v]",
            "-map", "[v]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "copy", captioned_scene,
        ],
        check=True,
    )

    srt_blocks.append(f"{idx + 1}\n{srt_stamp(elapsed)} --> {srt_stamp(elapsed + dur)}\n{line}\n\n")
    elapsed += dur
    list_lines.append(f"file 'scene_{idx}.mp4'\n")
    time.sleep(0.2)

with open("build/list.txt", "w", encoding="utf-8") as f:
    f.writelines(list_lines)

with open("output/captions.srt", "w", encoding="utf-8") as f:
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
        print("Music warning:", e)

final_video = "output/final_episode.mp4"
vol_db = CFG.get("music_volume_db", -26)
if has_bg:
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", stitched_file, "-stream_loop", "-1", "-i", bg_file,
            "-filter_complex", f"[1:a]volume={vol_db}dB[bg];[0:a][bg]amix=inputs=2:duration=first[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", final_video,
        ],
        check=True,
    )
else:
    subprocess.run(["cp", stitched_file, final_video], check=True)

thumb_file = "output/thumbnail.jpg"
if has_intro_img:
    normalize_vertical_image(intro_img, thumb_file)
else:
    subprocess.run(["ffmpeg", "-y", "-i", final_video, "-ss", "00:00:01", "-vframes", "1", thumb_file], check=True)

title_out = str(plan.get("title", TOPIC))[:60]
desc_out = str(plan.get("description", f"{TOPIC} {NICHE_CFG['tags']}"))
with open("output/metadata.txt", "w", encoding="utf-8") as f:
    f.write(f"NICHE:\n{NICHE_CFG['label']}\n\nTITLE:\n{title_out}\n\nDESCRIPTION:\n{desc_out}\n\nSOURCES & FACTS:\n{facts[:800]}\n")

upload_to_youtube(final_video, title_out, desc_out)

print("OUTPUT FILES:", os.listdir("output"))
print("DONE:", title_out)

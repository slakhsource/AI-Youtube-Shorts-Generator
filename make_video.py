import os
import sys
import json
import time
import base64
import asyncio
import subprocess
import requests
import edge_tts

topic = sys.argv[1].strip() if len(sys.argv) > 1 and sys.argv[1].strip() else "Why airplane windows have a tiny breathing hole"

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
CF_ACCOUNT = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
CF_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
TAVILY_KEY = os.environ.get("TAVILY_API_KEY", "").strip()
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
UNSPLASH_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
FREESOUND_KEY = os.environ.get("FREESOUND_API_KEY", "").strip()

CFG = {
    "series_name": "Hidden Mechanics",
    "voice": "en-US-AndrewNeural",
    "art_style": "editorial technical cutaway illustration, crisp ink linework on warm parchment and deep slate blue, dramatic rim lighting, museum infographic aesthetic, no text, no labels, no watermarks, vertical 9:16",
    "scenes_count": 5,
    "music_volume_db": -25,
}

if os.path.exists("series_config.json"):
    try:
        with open("series_config.json", "r", encoding="utf-8") as f:
            loaded = json.load(f)
            if isinstance(loaded, dict):
                CFG.update(loaded)
    except Exception as e:
        print("Config read warning:", e)

os.makedirs("build", exist_ok=True)
os.makedirs("output", exist_ok=True)


def gather_facts(query):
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
                parts = [data.get("answer", "")] + [x.get("content", "")[:300] for x in data.get("results", [])]
                joined = "\n".join(p for p in parts if p).strip()
                if joined:
                    return joined
        except Exception as e:
            print("Tavily skipped:", e)

    try:
        s = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": query, "format": "json"},
            headers={"User-Agent": "HiddenMechanicsBot/1.0"},
            timeout=20,
        )
        if s.status_code == 200:
            hits = s.get("query", {}).get("search", [])
            if hits:
                title = hits[0]["title"].replace(" ", "_")
                ext = requests.get(
                    f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}",
                    headers={"User-Agent": "HiddenMechanicsBot/1.0"},
                    timeout=20,
                )
                if ext.status_code == 200:
                    return ext.json().get("extract", "")
    except Exception as e:
        print("Wikipedia skipped:", e)

    return ""


def fallback_plan(facts_text):
    clean_fact = facts_text.split(".")[0].strip() if facts_text else ""
    line2 = clean_fact[:110] if len(clean_fact) > 20 else "A closer look at the mechanics shows why small details control the whole system."
    return {
        "title": topic[:58],
        "description": f"How {topic} works under the hood. #HiddenMechanics #Engineering #Science",
        "music_mood": "ambient documentary",
        "scenes": [
            {
                "mode": "diagram",
                "art_prompt": f"technical cutaway of {topic}",
                "search_query": topic[:24],
                "narration": f"Most people never notice the hidden mechanism behind {topic}.",
            },
            {
                "mode": "broll",
                "art_prompt": topic,
                "search_query": topic[:24],
                "narration": line2,
            },
            {
                "mode": "archive",
                "art_prompt": f"historical engineering study of {topic}",
                "search_query": topic[:24],
                "narration": "Early designs ran into real physical limits that forced smarter engineering.",
            },
            {
                "mode": "diagram",
                "art_prompt": f"cross section view of {topic}",
                "search_query": topic[:24],
                "narration": "Each component balances pressure, motion, and safety margins quietly.",
            },
            {
                "mode": "broll",
                "art_prompt": topic,
                "search_query": topic[:24],
                "narration": "Once you see how it operates, everyday objects look completely different.",
            },
        ],
    }


def extract_json_object(raw_text):
    if not raw_text:
        return None
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(ln for ln in lines if not ln.strip().startswith("```")).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) > 0:
            return parsed
    except Exception:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict) and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) > 0:
                return parsed
        except Exception:
            pass
    return None


def build_script(facts_text):
    scenes_target = int(CFG.get("scenes_count", 5))
    prompt = f"""You are the lead writer for "{CFG['series_name']}".
Write a crisp 45-second vertical explainer on: "{topic}".
Facts:
{facts_text}

Rules:
- Open directly with the core paradox or hidden mechanism in Scene 1.
- Use {scenes_target} scenes with clear, concise narration (10-15 words each).
- Mix modes across "diagram", "broll", and "archive".
- Never put text or labels inside art_prompt.

Return ONLY valid JSON:
{{
  "title": "Short title under 60 chars",
  "description": "1-2 sentence summary + 3 hashtags",
  "music_mood": "ambient documentary",
  "scenes": [
    {{
      "mode": "diagram",
      "art_prompt": "visual subject only",
      "search_query": "2-word query",
      "narration": "spoken line"
    }}
  ]
}}"""

    if GEMINI_KEY:
        models = ["gemini-2.0-flash", "gemini-1.5-flash"]
        try:
            m_res = requests.get(
                f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_KEY}",
                timeout=15,
            )
            if m_res.status_code == 200:
                found = [
                    item.get("name", "").replace("models/", "")
                    for item in m_res.json().get("models", [])
                    if "generateContent" in item.get("supportedGenerationMethods", []) and "gemini" in item.get("name", "")
                ]
                for m in found:
                    if m not in models:
                        models.insert(0, m)
        except Exception:
            pass

        for model_name in models[:4]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_KEY}",
                    json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                    timeout=35,
                )
                if r.status_code == 200:
                    txt = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                    obj = extract_json_object(txt)
                    if obj:
                        return obj
            except Exception as e:
                print(f"Gemini ({model_name}) skipped:", e)

    if GROQ_KEY:
        for g_model in ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                    json={
                        "model": g_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "response_format": {"type": "json_object"},
                    },
                    timeout=35,
                )
                if r.status_code == 200:
                    txt = r.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                    obj = extract_json_object(txt)
                    if obj:
                        return obj
            except Exception as e:
                print(f"Groq ({g_model}) skipped:", e)

    return fallback_plan(facts_text)


def narrate_line(text, out_wav):
    voice = CFG.get("voice", CFG.get("edge_fallback_voice", "en-US-AndrewNeural"))
    tmp_mp3 = out_wav + ".mp3"
    try:
        asyncio.run(edge_tts.Communicate(text, voice, rate="+4%").save(tmp_mp3))
        if os.path.exists(tmp_mp3) and os.path.getsize(tmp_mp3) > 0:
            subprocess.run(["ffmpeg", "-y", "-i", tmp_mp3, "-ar", "24000", "-ac", "1", out_wav], check=True)
            if os.path.exists(out_wav) and os.path.getsize(out_wav) > 0:
                return
    except Exception as e:
        print("Edge-TTS fallback to silent WAV:", e)

    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "4", out_wav],
        check=True,
    )


def get_duration(path):
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", path,
            ],
            timeout=15,
        ).decode().strip()
        val = float(out)
        return val if val > 0.5 else 4.0
    except Exception:
        return 4.0


def make_cf_art(subject, out_img, seed):
    if not (CF_ACCOUNT and CF_TOKEN):
        return False
    try:
        resp = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/ai/run/@cf/black-forest-labs/flux-1-schnell",
            headers={"Authorization": f"Bearer {CF_TOKEN}", "Content-Type": "application/json"},
            json={"prompt": f"{subject}, {CFG['art_style']}", "steps": 4, "seed": seed},
            timeout=50,
        )
        if resp.status_code == 200:
            b64 = resp.json().get("result", {}).get("image")
            if b64:
                with open(out_img, "wb") as f:
                    f.write(base64.b64decode(b64))
                return os.path.exists(out_img) and os.path.getsize(out_img) > 1000
    except Exception as e:
        print("Cloudflare art skipped:", e)
    return False


def get_pixabay_video(query, out_mp4):
    if not PIXABAY_KEY:
        return False
    try:
        res = requests.get("https://pixabay.com/api/videos/", params={"key": PIXABAY_KEY, "q": query, "per_page": 4}, timeout=20)
        if res.status_code == 200:
            hits = res.json().get("hits", [])
            if hits:
                url = hits[0].get("videos", {}).get("medium", {}).get("url")
                if url:
                    vid = requests.get(url, timeout=45)
                    if vid.status_code == 200 and len(vid.content) > 10000:
                        with open(out_mp4, "wb") as f:
                            f.write(vid.content)
                        return True
    except Exception as e:
        print("Pixabay skipped:", e)
    return False


def get_archive_photo(query, out_img):
    try:
        ov = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query, "page_size": 4, "license_type": "commercial"},
            headers={"User-Agent": "HiddenMechanicsBot/1.0"},
            timeout=20,
        )
        if ov.status_code == 200:
            results = ov.json().get("results", [])
            if results and results[0].get("url"):
                img_r = requests.get(results[0]["url"], timeout=25)
                if img_r.status_code == 200 and len(img_r.content) > 10000:
                    with open(out_img, "wb") as f:
                        f.write(img_r.content)
                    return True
    except Exception as e:
        print("Openverse skipped:", e)

    if UNSPLASH_KEY:
        try:
            u = requests.get(
                "https://api.unsplash.com/search/photos",
                params={"query": query, "per_page": 3, "orientation": "portrait"},
                headers={"Authorization": f"Client-ID {UNSPLASH_KEY}"},
                timeout=20,
            )
            if u.status_code == 200:
                results = u.json().get("results", [])
                if results:
                    img_url = results[0].get("urls", {}).get("regular")
                    if img_url:
                        img_r = requests.get(img_url, timeout=25)
                        if img_r.status_code == 200 and len(img_r.content) > 10000:
                            with open(out_img, "wb") as f:
                                f.write(img_r.content)
                            return True
        except Exception as e:
            print("Unsplash skipped:", e)
    return False


facts = gather_facts(topic)
plan = build_script(facts)

concat_lines = []
srt_entries = []
cursor_sec = 0.0

for i, sc in enumerate(plan["scenes"]):
    narration_text = str(sc.get("narration", topic)).strip() or topic
    wav_path = f"build/voice_{i}.wav"
    narrate_line(narration_text, wav_path)
    dur = get_duration(wav_path)
    frames = max(int(dur * 30), 30)
    scene_mp4 = f"build/scene_{i}.mp4"
    mode = sc.get("

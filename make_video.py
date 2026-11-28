import os, sys, json, time, base64, subprocess, requests, asyncio, edge_tts, soundfile as sf

topic = sys.argv[1].strip() if len(sys.argv) > 1 and sys.argv[1].strip() else "Why airplane windows have a tiny breathing hole"

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
CF_ACCOUNT = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
CF_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "")
TAVILY_KEY = os.environ.get("TAVILY_API_KEY", "")
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
UNSPLASH_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "")
FREESOUND_KEY = os.environ.get("FREESOUND_API_KEY", "")

with open("series_config.json", "r", encoding="utf-8") as f:
    CFG = json.load(f)

os.makedirs("build", exist_ok=True)
os.makedirs("output", exist_ok=True)

# 1. FACT-CHECKED RESEARCH BRIEF (Tavily -> Wikipedia fallback)
def gather_facts(query):
    if TAVILY_KEY:
        try:
            r = requests.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {TAVILY_KEY}", "Content-Type": "application/json"},
                json={"query": query, "search_depth": "basic", "max_results": 4, "include_answer": True},
                timeout=30
            ).json()
            snippets = [r.get("answer", "")] + [x.get("content", "")[:350] for x in r.get("results", [])]
            return "\n".join(s for s in snippets if s)
        except Exception as e:
            print("Tavily fallback to Wikipedia:", e)
    try:
        s = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": query, "format": "json"},
            headers={"User-Agent": "HiddenMechanicsBot/1.0"},
            timeout=20
        ).json()
        hits = s.get("query", {}).get("search", [])
        if hits:
            title = hits[0]["title"].replace(" ", "_")
            ext = requests.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}",
                headers={"User-Agent": "HiddenMechanicsBot/1.0"},
                timeout=20
            ).json()
            return ext.get("extract", "")
    except Exception as e:
        print("Wikipedia lookup skipped:", e)
    return ""

facts = gather_facts(topic)

# 2. 3-ACT DOCUMENTARY SCRIPT (Gemini -> Groq fallback)
prompt = f"""You are the lead showrunner for "{CFG['series_name']}".
Write a gripping 50-second vertical documentary explainer on: "{topic}".
VERIFIED RESEARCH FACTS:
{facts}

RULES:
- Scene 1 (0-3s): Open mid-mystery or paradox. Never say "Welcome" or "Did you know".
- Ground the explanation in concrete numbers, dates, or engineering details from the facts above.
- Alternate visual modes across {CFG['scenes_count']} scenes:
  * "diagram": custom signature artwork showing internal mechanisms or metaphors
  * "broll": real motion footage (Pixabay)
  * "archive": real historical/editorial photography (Openverse / Unsplash)
- Keep each narration line tight (11-16 words).

Return ONLY valid JSON:
{{
  "title": "Curiosity-gap title under 60 chars",
  "description": "2-sentence factual summary + 3 relevant hashtags",
  "music_mood": "2-word ambient documentary mood",
  "scenes": [
    {{
      "mode": "diagram",
      "art_prompt": "detailed visual subject without any text or words",
      "search_query": "2-word clean search term",
      "narration": "spoken sentence"
    }}
  ]
}}"""

def build_script():
    if GEMINI_KEY:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_KEY}",
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                timeout=45
            )
            r.raise_for_status()
            return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            print("Gemini fallback to Groq:", e)
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
        json={
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"}
        },
        timeout=45
    )
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])

plan = build_script()

# 3. STUDIO VOICE ENGINE (Kokoro-82M primary -> Edge-TTS fallback)
kokoro_pipe = None
try:
    from kokoro import KPipeline
    lang_code = "b" if CFG["kokoro_voice"].startswith("b") else "a"
    kokoro_pipe = KPipeline(lang_code=lang_code)
except Exception as e:
    print("Kokoro unavailable, using Edge-TTS:", e)

def narrate(text, out_wav):
    if kokoro_pipe is not None:
        try:
            chunks = [audio for _, _, audio in kokoro_pipe(text, voice=CFG["kokoro_voice"], speed=1.03)]
            if chunks:
                import numpy as np
                sf.write(out_wav, np.concatenate(chunks), 24000)
                return
        except Exception as e:
            print("Kokoro line fallback:", e)
    tmp_mp3 = out_wav + ".mp3"
    asyncio.run(edge_tts.Communicate(text, CFG["edge_fallback_voice"], rate="+4%").save(tmp_mp3))
    subprocess.run(["ffmpeg", "-y", "-i", tmp_mp3, out_wav], check=True)

def audio_duration(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ]).decode().strip())

# 4. MULTI-SOURCE VISUAL FETCHERS (Cloudflare FLUX, Pixabay, Openverse, Unsplash)
def make_cf_art(subject, out_img, seed):
    if not (CF_ACCOUNT and CF_TOKEN):
        return False
    try:
        resp = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/ai/run/@cf/black-forest-labs/flux-1-schnell",
            headers={"Authorization": f"Bearer {CF_TOKEN}", "Content-Type": "application/json"},
            json={"prompt": f"{subject}, {CFG['art_style']}", "steps": 4, "seed": seed},
            timeout=60
        ).json()
        b64 = resp.get("result", {}).get("image")
        if b64:
            with open(out_img, "wb") as f:
                f.write(base64.b64decode(b64))
            return True
    except Exception as e:
        print("Cloudflare art fallback:", e)
    return False

def get_pixabay_video(query, out_mp4):
    if not PIXABAY_KEY:
        return False
    try:
        res = requests.get("https://pixabay.com/api/videos/", params={"key": PIXABAY_KEY, "q": query, "per_page": 5}, timeout=25).json()
        hits = res.get("hits", [])
        if hits:
            url = hits[0]["videos"]["medium"]["url"]
            with open(out_mp4, "wb") as f:
                f.write(requests.get(url, timeout=60).content)
            return True
    except Exception as e:
        print("Pixabay fallback:", e)
    return False

def get_archive_photo(query, out_img):
    try:
        ov = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query, "page_size": 5, "license_type": "commercial"},
            headers={"User-Agent": "HiddenMechanicsBot/1.0"},
            timeout=20
        ).json()
        results = ov.get("results", [])
        if results and results[0].get("url"):
            img_r = requests.get(results[0]["url"], timeout=30)
            if img_r.status_code == 200 and len(img_r.content) > 10000:
                with open(out_img, "wb") as f:
                    f.write(img_r.content)
                return True
    except Exception as e:
        print("Openverse fallback to Unsplash:", e)
    if UNSPLASH_KEY:
        try:
            u = requests.get(
                "https://api.unsplash.com/search/photos",
                params={"query": query, "per_page": 3, "orientation": "portrait"},
                headers={"Authorization": f"Client-ID {UNSPLASH_KEY}"},
                timeout=20
            ).json()
            if u.get("results"):
                img_url = u["results"][0]["urls"]["regular"]
                with open(out_img, "wb") as f:
                    f.write(requests.get(img_url, timeout=30).content)
                return True
        except Exception as e:
            print("Unsplash fallback:", e)
    return False

# 5. ASSEMBLE VERTICAL 1080x1920 SCENES
concat_lines = []
for i, sc in enumerate(plan["scenes"]):
    wav_path = f"build/voice_{i}.wav"
    narrate(sc["narration"], wav_path)
    dur = audio_duration(wav_path)
    frames = max(int(dur * 30), 30)
    scene_mp4 = f"build/scene_{i}.mp4"
    mode = sc.get("mode", "diagram")
    q = sc.get("search_query", topic)

    rendered = False
    if mode == "broll":
        raw_vid = f"build/raw_{i}.mp4"
        if get_pixabay_video(q, raw_vid):
            subprocess.run([
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", raw_vid, "-i", wav_path,
                "-t", f"{dur:.3f}",
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", scene_mp4
            ], check=True)
            rendered = True

    if not rendered:
        img_path = f"build/img_{i}.jpg"
        got_img = False
        if mode == "diagram":
            got_img = make_cf_art(sc.get("art_prompt", topic), img_path, seed=400 + i)
        if not got_img:
            got_img = get_archive_photo(q, img_path)
        if not got_img:
            got_img = make_cf_art(sc.get("art_prompt", topic), img_path, seed=700 + i)

        if got_img:
            zoom_expr = "min(zoom+0.0008,1.12)" if i % 2 == 0 else "max(1.12-0.0008*on,1.0)"
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", img_path, "-i", wav_path,
                "-t", f"{dur:.3f}",
                "-vf", f"scale=1200:2133:force_original_aspect_ratio=increase,crop=1200:2133,zoompan=z='{zoom_expr}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", scene_mp4
            ], check=True)
        else:
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=#141B29:s=1080x1920:r=30", "-i", wav_path,
                "-t", f"{dur:.3f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", scene_mp4
            ], check=True)

    concat_lines.append(f"file 'scene_{i}.mp4'\n")
    time.sleep(0.5)

with open("build/list.txt", "w") as f:
    f.writelines(concat_lines)

stitched = "build/stitched.mp4"
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "build/list.txt", "-c", "copy", stitched], check=True)

# 6. WORD-LEVEL CAPTIONS (Groq Whisper)
srt_path = "build/captions.srt"
has_subs = False
if GROQ_KEY:
    try:
        with open(stitched, "rb") as vf:
            tr = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {GROQ_KEY}"},
                files={"file": ("stitched.mp4", vf, "video/mp4")},
                data={"model": "whisper-large-v3-turbo", "response_format": "verbose_json", "timestamp_granularities[]": "word"},
                timeout=60
            ).json()
        words = tr.get("words", [])
        def ts(t):
            return f"{int(t//3600):02d}:{int((t%3600)//60):02d}:{int(t%60):02d},{int((t-int(t))*1000):03d}"
        chunks = [words[j:j+3] for j in range(0, len(words), 3)]
        with open(srt_path, "w", encoding="utf-8") as sf_out:
            for c_i, grp in enumerate(chunks, 1):
                line = " ".join(w["word"].strip() for w in grp).upper()
                sf_out.write(f"{c_i}\n{ts(grp[0]['start'])} --> {ts(grp[-1]['end'])}\n{line}\n\n")
        has_subs = len(chunks) > 0
    except Exception as e:
        print("Captions skipped:", e)

# 7. SUBTLE AMBIENT AUDIO BED (Freesound) + FINAL RENDER
bg_mp3 = "build/bg.mp3"
has_music = False
if FREESOUND_KEY:
    try:
        fs = requests.get(
            "https://freesound.org/apiv2/search/text/",
            params={"query": f"{plan.get('music_mood', 'ambient documentary')} underscore", "filter": "duration:[30 TO 180]", "fields": "previews", "token": FREESOUND_KEY},
            timeout=25
        ).json()
        if fs.get("results"):
            prev = fs["results"][0]["previews"]["preview-hq-mp3"]
            with open(bg_mp3, "wb") as mf:
                mf.write(requests.get(prev, timeout=45).content)
            has_music = True
    except Exception as e:
        print("Music skipped:", e)

final_mp4 = "output/final_episode.mp4"
sub_style = f"subtitles={srt_path}:force_style='FontName=DejaVu Sans,FontSize=15,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=260'"

if has_music and has_subs:
    subprocess.run([
        "ffmpeg", "-y", "-i", stitched, "-stream_loop", "-1", "-i", bg_mp3,
        "-filter_complex", f"[0:v]{sub_style}[v];[1:a]volume={CFG['music_volume_db']}dB[bg];[0:a][bg]amix=inputs=2:duration=first[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", final_mp4
    ], check=True)
elif has_subs:
    subprocess.run(["ffmpeg", "-y", "-i", stitched, "-vf", sub_style, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "copy", final_mp4], check=True)
else:
    subprocess.run(["cp", stitched, final_mp4], check=True)

# 8. GENERATE COVER THUMBNAIL + UPLOAD METADATA
make_cf_art(f"dramatic hero shot of {topic}, high contrast editorial cover", "output/thumbnail.jpg", seed=999)
with open("output/metadata.txt", "w", encoding="utf-8") as mf:
    mf.write(f"TITLE:\n{plan['title']}\n\nDESCRIPTION:\n{plan['description']}\n\nSOURCES & FACTS:\n{facts[:600]}\n")

print("DONE:", plan["title"])

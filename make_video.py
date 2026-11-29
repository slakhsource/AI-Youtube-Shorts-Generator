def build_script():
    if GEMINI_KEY:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_KEY.strip()}",
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
                timeout=45
            )
            r.raise_for_status()
            return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            print("Gemini fallback to Groq:", e)

    if GROQ_KEY:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY.strip()}", "Content-Type": "application/json"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"}
                },
                timeout=45
            )
            r.raise_for_status()
            return json.loads(r.json()["choices"][0]["message"]["content"])
        except Exception as e:
            print("Groq fallback triggered:", e)

    summary_line = (facts.split(".")[0] if facts else topic)[:120]
    return {
        "title": topic[:58],
        "description": f"An inside look at {topic}. {summary_line}. #Explainer #HiddenMechanics #Science",
        "music_mood": "ambient documentary",
        "scenes": [
            {"mode": "diagram", "art_prompt": f"cutaway diagram of {topic}", "search_query": topic[:25], "narration": f"Most people never see what really happens behind {topic}."},
            {"mode": "broll", "art_prompt": topic, "search_query": topic[:25], "narration": "A closer look at the mechanics reveals why small details matter most."},
            {"mode": "archive", "art_prompt": f"historical engineering view of {topic}", "search_query": topic[:25], "narration": "Engineers designed around real-world pressure, friction, and limits."},
            {"mode": "diagram", "art_prompt": f"cross section view of {topic}", "search_query": topic[:25], "narration": "Every part balances force and stability so the system holds steady."},
            {"mode": "broll", "art_prompt": topic, "search_query": topic[:25], "narration": "Once you spot this hidden detail, the whole system makes sense."}
        ]
    }

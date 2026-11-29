def build_script():
    # 1. Try Gemini using available generateContent models
    if GEMINI_KEY:
        api_key = GEMINI_KEY.strip()
        candidate_models = []
        try:
            m_resp = requests.get(
                f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}",
                timeout=20
            )
            m_resp.raise_for_status()
            for item in m_resp.json().get("models", []):
                methods = item.get("supportedGenerationMethods", [])
                if "generateContent" in methods:
                    name = item.get("name", "").replace("models/", "")
                    if "flash" in name or "gemini" in name:
                        candidate_models.append(name)
        except Exception as e:
            print("Gemini model list check skipped:", e)

        for fallback_name in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest"]:
            if fallback_name not in candidate_models:
                candidate_models.append(fallback_name)

        for model_name in candidate_models[:4]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}",
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"}
                    },
                    timeout=45
                )
                r.raise_for_status()
                return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            except Exception as e:
                print(f"Gemini model {model_name} skipped:", e)

    # 2. Try Groq safely without raising unhandled HTTPError
    if GROQ_KEY:
        groq_key = GROQ_KEY.strip()
        for groq_model in ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {groq_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": groq_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "response_format": {"type": "json_object"}
                    },
                    timeout=45
                )
                if r.status_code == 200:
                    return json.loads(r.json()["choices"][0]["message"]["content"])
                print(f"Groq model {groq_model} returned {r.status_code}: {r.text[:200]}")
            except Exception as e:
                print(f"Groq model {groq_model} skipped:", e)

    # 3. Safe local fallback from research facts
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

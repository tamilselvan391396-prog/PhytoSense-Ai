import os
import json
import base64
import time
from typing import Any

import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

APP_NAME = "PhytoSense AI API"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_AUDIO_BYTES = 15 * 1024 * 1024

app = FastAPI(title=APP_NAME, version="1.0.0")
_REQUESTS = {}

allowed_origins = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins or ["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

RESULT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "status": {"type": "STRING"},
        "title": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "confidence": {"type": "NUMBER"},
        "confidence_note": {"type": "STRING"},
        "possible_causes": {"type": "ARRAY", "items": {"type": "STRING"}},
        "visual_or_audio_evidence": {"type": "ARRAY", "items": {"type": "STRING"}},
        "recommendations": {"type": "ARRAY", "items": {"type": "STRING"}},
        "follow_up_checks": {"type": "ARRAY", "items": {"type": "STRING"}},
        "needs_expert": {"type": "BOOLEAN"},
        "disclaimer": {"type": "STRING"}
    },
    "required": [
        "status", "title", "summary", "confidence", "confidence_note",
        "possible_causes", "visual_or_audio_evidence", "recommendations",
        "follow_up_checks", "needs_expert", "disclaimer"
    ]
}

PLANT_PROMPT = """
You are PhytoSense AI, a cautious agricultural crop-health screening assistant.
Analyze the attached plant photograph for visible plant disease AND physiological disorders.
Crop selected by user: {crop}.
Return a conservative screening result, not a definitive diagnosis.

Rules:
- First assess whether the image is clear and actually shows a plant/plant part. If not, say "Image unsuitable" and ask for a better image.
- Describe only visible evidence (spots, lesions, chlorosis, necrosis, curling, wilting, mosaic, mildew-like growth, pest damage, etc.).
- Give up to 3 plausible causes, ranked, and explicitly distinguish infectious disease from abiotic/physiological possibilities.
- Consider nutrient deficiency, water stress, heat/sun scorch, salinity, herbicide injury and natural senescence only when evidence supports them.
- A single photo cannot confirm nutrient deficiency, pathogen identity, or root/soil/water causes. Recommend relevant follow-up checks such as underside-of-leaf inspection, whole-plant photo, soil pH/EC, irrigation review, or lab/extension diagnosis.
- Do not prescribe pesticide brands, dosages, tank mixes, or chemical schedules. Avoid risky treatment claims.
- Do not invent a confidence score. Confidence is a rough model-estimated screening confidence, not calibrated probability. Use 0 when image is unsuitable or evidence is insufficient.
- If no likely cause can be distinguished, clearly say "Uncertain — more evidence needed".
- Keep recommendations practical and low-risk (isolate/mark plant, photograph progression, avoid overhead watering where relevant, consult local agricultural extension officer).
- Return only JSON matching the requested schema. No markdown fences.
"""

AUDIO_PROMPT = """
You are PhytoSense AI, a cautious agricultural bioacoustics screening assistant.
Analyze the attached field recording for possible insect-related acoustic activity.
Crop/field context: {crop}.
Return a screening result, not a confirmed species identification.

Rules:
- Listen for non-speech acoustic cues: chirping, stridulation, buzzing, wing beats, chewing/clicking, rustling, or other patterns. Also consider birds, frogs, wind, machinery, human noise and recording artifacts.
- State whether insect-like activity is audible, uncertain, or not evident.
- Suggest a likely broad group (for example cricket/grasshopper, cicada, bee/wasp-like buzzing, moth/beetle activity) ONLY if the sound supports it. Never claim an exact species unless unmistakable and still label it tentative.
- A phone microphone may miss ultrasonic or very quiet pest sounds. Absence in the clip does not prove absence in the field.
- Do not infer crop damage or pest infestation from sound alone.
- If the clip is silent, clipped, noisy, too short, or speech-dominated, say so and ask for a better recording.
- Do not invent a confidence score. Confidence is a rough model-estimated screening confidence, not calibrated probability. Use 0 when evidence is insufficient.
- Recommend follow-up: repeat recordings at different times, move closer without disturbing insects, record 10–20 seconds, reduce wind/traffic noise, and inspect the crop visually.
- Return only JSON matching the requested schema. No markdown fences.
"""

def parse_model_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        if text.endswith("```"):
            text = text[:-3]
    try:
        data = json.loads(text)
    except Exception:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("The AI returned an unreadable result. Please try again.")
        data = json.loads(text[start:end + 1])

    # Normalize and constrain response shape for the frontend.
    data.setdefault("status", "AI screening result")
    data.setdefault("title", "Screening complete")
    data.setdefault("summary", "The model did not provide a summary.")
    data.setdefault("confidence", 0)
    data["confidence"] = max(0.0, min(1.0, float(data.get("confidence") or 0)))
    for key in ("possible_causes", "visual_or_audio_evidence", "recommendations", "follow_up_checks"):
        if not isinstance(data.get(key), list):
            data[key] = []
        data[key] = [str(x)[:400] for x in data[key][:6]]
    data.setdefault("confidence_note", "Model-estimated screening confidence; not a calibrated probability.")
    data.setdefault("needs_expert", True)
    data.setdefault("disclaimer", "AI screening only. Confirm important crop-health decisions with an agricultural expert or diagnostic laboratory.")
    return data

def enforce_rate_limit(request: Request):
    now = time.time()
    client_ip = request.client.host if request.client else "unknown"
    recent = [t for t in _REQUESTS.get(client_ip, []) if now - t < 60]
    if len(recent) >= 8:
        raise HTTPException(status_code=429, detail="Too many scans from this connection. Please wait one minute.")
    recent.append(now)
    _REQUESTS[client_ip] = recent

async def call_gemini(prompt: str, file_bytes: bytes, mime_type: str) -> dict[str, Any]:
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=503, detail="Cloud AI is not configured. Add GEMINI_API_KEY to your Render service environment variables.")
    payload = {
        "contents": [{
            "role": "user",
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(file_bytes).decode("ascii")}}
            ]
        }],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseSchema": RESULT_SCHEMA
        }
    }
    headers = {"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"}
    timeout = httpx.Timeout(120.0, connect=20.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            response = await client.post(GEMINI_URL, headers=headers, json=payload)
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="The AI service took too long. Please try again.")
        except httpx.RequestError:
            raise HTTPException(status_code=502, detail="Could not reach the cloud AI service. Please try again.")
    if response.status_code == 401 or response.status_code == 403:
        raise HTTPException(status_code=503, detail="Gemini API key was rejected. Check GEMINI_API_KEY in Render.")
    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="Cloud AI rate limit reached. Wait a little and try again.")
    if response.status_code >= 400:
        try:
            detail = response.json().get("error", {}).get("message", "AI provider error")
        except Exception:
            detail = "AI provider error"
        raise HTTPException(status_code=502, detail=f"Cloud AI error: {detail[:240]}")
    try:
        body = response.json()
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        return parse_model_json(text)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="The AI response could not be parsed. Please try again.")

@app.get("/")
def root():
    return {
        "service": APP_NAME,
        "status": "online",
        "provider": "Google Gemini API",
        "model": GEMINI_MODEL,
        "cloud_ai_configured": bool(GEMINI_API_KEY),
        "message": "Plant image and insect audio screening endpoints are available."
    }

@app.get("/health")
def health():
    return {
        "ok": True,
        "provider": "Google Gemini API",
        "model": GEMINI_MODEL,
        "cloud_ai_configured": bool(GEMINI_API_KEY)
    }

@app.post("/analyze-image")
async def analyze_image(request: Request, image: UploadFile = File(...), crop: str = Form("unknown")):
    enforce_rate_limit(request)
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload a valid plant image.")
    data = await image.read()
    if not data:
        raise HTTPException(status_code=400, detail="The image file is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large. Maximum size is 10 MB.")
    prompt = PLANT_PROMPT.format(crop=crop[:60])
    result = await call_gemini(prompt, data, image.content_type.split(";")[0].strip())
    result["analysis_type"] = "plant_image_screening"
    return result

@app.post("/analyze-audio")
async def analyze_audio(request: Request, audio: UploadFile = File(...), crop: str = Form("unknown")):
    enforce_rate_limit(request)
    if not (audio.content_type or "").startswith("audio/"):
        raise HTTPException(status_code=400, detail="Please upload a valid audio recording.")
    data = await audio.read()
    if not data:
        raise HTTPException(status_code=400, detail="The audio file is empty.")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio is too large. Maximum size is 20 MB.")
    prompt = AUDIO_PROMPT.format(crop=crop[:60])
    result = await call_gemini(prompt, data, audio.content_type.split(";")[0].strip())
    result["analysis_type"] = "insect_audio_screening"
    return result

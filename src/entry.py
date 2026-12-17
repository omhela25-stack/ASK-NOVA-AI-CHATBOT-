import json
import base64
from urllib.parse import urlsplit
from workers import WorkerEntrypoint, Response, fetch

GENERAL_MODEL = "openai/gpt-oss-120b"
CODING_MODEL = "qwen/qwen3.8-27b"
WHISPER_MODEL = "whisper-large-v3-turbo"

SYSTEM_PROMPT = """You are NOVA AI, a helpful, accurate AI assistant.
Be clear, friendly, and practical. Provide complete, well-formatted code when useful."""

CODING_KEYWORDS = (
    "python", "code", "coding", "program", "debug", "error", "bug",
    "function", "javascript", "html", "css", "sql", "algorithm",
    "streamlit", "api"
)

def json_response(data, status=200):
    return Response.json(data, status=status, headers={
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization",
    })

def choose_model(prompt):
    prompt = prompt.lower()
    return CODING_MODEL if any(word in prompt for word in CODING_KEYWORDS) else GENERAL_MODEL

class Default(WorkerEntrypoint):
    async def fetch(self, request):
        method = request.method
        path = urlsplit(request.url).path.rstrip("/") or "/"

        if method == "OPTIONS":
            return Response("", status=204, headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization",
                "Access-Control-Max-Age": "86400",
            })

        if path in ("/", "/health") and method == "GET":
            return json_response({"ok": True, "service": "NOVA AI backend",
                                  "routes": ["/api/chat", "/api/transcribe"]})

        if method != "POST":
            return json_response({"error": "Method not allowed"}, 405)
        if path == "/api/chat":
            return await self.chat(request)
        if path == "/api/transcribe":
            return await self.transcribe(request)
        return json_response({"error": "Route not found"}, 404)

    async def chat(self, request):
        api_key = getattr(self.env, "GROQ_API_KEY", None)
        if not api_key:
            return json_response({"error": "GROQ_API_KEY secret is not configured."}, 500)
        try:
            body = await request.json()
        except Exception:
            return json_response({"error": "Request body must be valid JSON."}, 400)

        messages = body.get("messages", [])
        user_name = str(body.get("user_name", "there"))[:80]
        if not isinstance(messages, list) or not messages:
            return json_response({"error": "messages must be a non-empty array."}, 400)

        clean = []
        for item in messages[-30:]:
            if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
                clean.append({"role": item["role"], "content": item["content"][:20000]})
        if not clean or clean[-1]["role"] != "user":
            return json_response({"error": "The last message must be from the user."}, 400)

        model = choose_model(clean[-1]["content"])
        system = SYSTEM_PROMPT + f" The user's name is {user_name}. Use it naturally when appropriate."
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}] + clean,
            "temperature": 0.7,
            "max_completion_tokens": 2048,
        }
        try:
            upstream = await fetch("https://api.groq.com/openai/v1/chat/completions", {
                "method": "POST",
                "headers": {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                "body": json.dumps(payload),
            })
            result = await upstream.json()
            if upstream.status >= 400:
                error = result.get("error", {}).get("message", "Groq request failed.")
                return json_response({"error": error}, upstream.status)
            return json_response({
                "reply": result["choices"][0]["message"]["content"],
                "model": model,
            })
        except Exception as exc:
            return json_response({"error": f"Chat request failed: {str(exc)}"}, 502)

    async def transcribe(self, request):
        api_key = getattr(self.env, "GROQ_API_KEY", None)
        if not api_key:
            return json_response({"error": "GROQ_API_KEY secret is not configured."}, 500)
        try:
            body = await request.json()
            audio_b64 = body.get("audio_base64")
            if not audio_b64:
                return json_response({"error": "audio_base64 is required."}, 400)
            audio = base64.b64decode(audio_b64)
            if len(audio) > 20 * 1024 * 1024:
                return json_response({"error": "Audio exceeds the 20 MB limit."}, 413)

            from js import Blob, FormData, Uint8Array
            data = Uint8Array.new(len(audio))
            for i, value in enumerate(audio):
                data[i] = value
            blob = Blob.new([data], {"type": body.get("content_type", "audio/wav")})
            form = FormData.new()
            form.append("file", blob, body.get("filename", "recording.wav"))
            form.append("model", WHISPER_MODEL)
            form.append("response_format", "json")

            upstream = await fetch("https://api.groq.com/openai/v1/audio/transcriptions", {
                "method": "POST",
                "headers": {"Authorization": f"Bearer {api_key}"},
                "body": form,
            })
            result = await upstream.json()
            if upstream.status >= 400:
                error = result.get("error", {}).get("message", "Transcription failed.")
                return json_response({"error": error}, upstream.status)
            return json_response({"text": result.get("text", "")})
        except Exception as exc:
            return json_response({"error": f"Transcription failed: {str(exc)}"}, 502)

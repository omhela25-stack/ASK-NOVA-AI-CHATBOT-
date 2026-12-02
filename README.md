# NOVA AI — Cloudflare backend

This is a Python Worker API to replace the server-side part of the old Streamlit app.
The Streamlit UI and `streamlit-mic-recorder` do not run in this Worker; keep the UI on Cloudflare Pages.

## Setup

Install Node.js LTS and `uv`, open this folder in VS Code, then run:

```bash
uv sync
npx wrangler login
npx wrangler secret put GROQ_API_KEY
```

Paste your Groq API key when prompted. Never put it in code, GitHub, or frontend JavaScript.

## Run locally

```bash
uv run pywrangler dev
```

Health check: `GET http://localhost:8787/health`

## Deploy

```bash
uv run pywrangler deploy
```

Wrangler prints your Worker URL, e.g. `https://nova-ai-backend.YOUR-SUBDOMAIN.workers.dev`.

## Chat API

`POST https://YOUR-WORKER-URL/api/chat`

```json
{
  "user_name": "Om",
  "messages": [{"role": "user", "content": "Hello NOVA"}]
}
```

Returns:

```json
{"reply": "Hello! How can I help?", "model": "openai/gpt-oss-120b"}
```

Send recent conversation history as `{role, content}` items. Coding prompts select
`qwen/qwen3.8-27b`; other prompts select `openai/gpt-oss-120b`.

## Audio transcription API

`POST https://YOUR-WORKER-URL/api/transcribe`

```json
{
  "audio_base64": "BASE64_AUDIO_BYTES",
  "filename": "recording.wav",
  "content_type": "audio/wav"
}
```

Returns `{"text": "recognized speech"}`. The frontend must base64-encode the recorded audio.

## Frontend connection example

```javascript
const response = await fetch("https://YOUR-WORKER-URL/api/chat", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ user_name: userName, messages: chatHistory })
});
const data = await response.json();
if (!response.ok) throw new Error(data.error || "NOVA request failed");
const novaReply = data.reply;
```

## Important

- `streamlit`, `streamlit-mic-recorder`, `requests`, and `groq` are not needed here.
  This Worker uses Cloudflare's `fetch()` API to call Groq directly.
- Browser speech synthesis can remain in the frontend.
- CORS is open (`*`) for initial setup. Restrict it to your Pages domain before production.

# MVP Web Chatbot UI

Basic 2-panel UI for RAG visualization:

- Left panel: chatbot conversation.
- Right panel: processing pipeline stages:
  1) Input -> Text
  2) Text -> LLM (direct path)
  3) Text -> Encoder
  4) Encoder -> Vector DB
  5) Retrieved docs -> Context
  6) Context + Question -> Final LLM

## Run

From `rag_vlxd/mvp_ui`:

```powershell
python -m http.server 5500
```

Open:

- http://localhost:5500

Make sure your API Worker is deployed and healthy:

- `https://<worker-domain>/health`

Then set `API Base URL` in UI and start asking questions.

# RAG VLXD Project

This project is isolated from the current ETL pipeline and provides a hybrid RAG workflow:

- Local Python ingest reads `output/vlxd_tong_hop.csv`, normalizes rows, and pushes chunks.
- Cloudflare Worker serves `/ingest`, `/query`, and `/health`.
- Retrieval context is merged with the original user question before answer generation.

## Structure

- `ingest/`: Local Python ingest pipeline.
- `api/`: Cloudflare Worker API.
- `contracts/`: JSON schemas for ingest and query payloads.
- `docs/`: Architecture, prompt guardrails, and evaluation plan.

## High-level Flow

1. Run local ingest to parse and chunk CSV records.
2. Ingest endpoint embeds chunks and upserts vectors into Cloudflare Vectorize.
3. Query endpoint runs dual-path:
   - Keeps original question as-is.
   - Encodes question, retrieves top-k context from vector store.
4. LLM (`@cf/meta/llama-3.1-8b-instruct-fast`) answers with grounded context.

## Quick Start

1. Configure ingest environment from `ingest/.env.example`.
2. Configure Worker environment from `api/.dev.vars.example` and `api/wrangler.toml`.
3. Create Vectorize index (one-time):
   - `cd api`
   - `npx wrangler vectorize create rag-vlxd-index --dimensions=1024 --metric=cosine`
4. Deploy Worker:
   - `cd api`
   - `npm install`
   - `npx wrangler secret put AUTH_TOKEN`
   - `npm run deploy`python
5. Run local ingest:
   - `cd ../ingest`
   - `python -m venv .venv`
   - `.venv\\Scripts\\pip install -r requirements.txt`
   - `.venv\\Scripts\\python ingest_csv.py --csv-path "..\\..\\output\\vlxd_tong_hop.csv"`

## Notes

- The original ETL project remains unchanged.
- Ingest supports idempotent document IDs (`source_file + stt + material_name` based hash).
- A basic MVP web UI is available at `mvp_ui/` for chat + pipeline visualization.

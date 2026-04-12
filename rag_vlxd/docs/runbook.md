# Runbook

## 1) Deploy API Worker

1. Go to `rag_vlxd/api`.
2. Install deps: `npm install`
3. Create Vectorize index (one-time):
   - `npx wrangler vectorize create rag-vlxd-index --dimensions=1024 --metric=cosine`
4. Update `wrangler.toml`:
   - `vectorize.index_name`
   - `vars` values
5. Set secret token:
   - `npx wrangler secret put AUTH_TOKEN`
6. Deploy:
   - `npm run deploy`

## 2) Local Ingest Setup

1. Go to `rag_vlxd/ingest`.
2. Create and activate virtualenv.
3. Install deps: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set:
   - `RAG_API_BASE_URL`
   - `RAG_API_TOKEN`
5. Run dry-run:
   - `python ingest_csv.py --csv-path "..\\..\\output\\vlxd_tong_hop.csv" --dry-run`
6. Run ingest:
   - `python ingest_csv.py --csv-path "..\\..\\output\\vlxd_tong_hop.csv"`

## 3) Query Test

```bash
curl -X POST "https://<worker-domain>/query" ^
  -H "Content-Type: application/json" ^
  -d "{\"question\":\"Gia co VAT cua thep hop la bao nhieu?\",\"topK\":5}"
```

## 4) Ingest Test

```bash
curl -X POST "https://<worker-domain>/ingest" ^
  -H "Authorization: Bearer <AUTH_TOKEN>" ^
  -H "Content-Type: application/json" ^
  -d "{\"chunks\":[{\"id\":\"demo-1\",\"text\":\"Thong tin vat lieu mau\",\"metadata\":{\"ten_vat_lieu\":\"Mau\",\"nhom_vat_lieu\":\"Mau\",\"nha_cung_cap\":\"Demo\",\"source_file\":\"demo.csv\",\"loai_file\":\"excel\"}}]}"
```

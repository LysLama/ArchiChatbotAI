# DETAILED THESIS CONTENT PROPOSAL

This document is organized according to your requested structure:

1. Data: Data Collection, Features, Data Preprocessing, Feature Engineering
2. Model Architecture: Architecture, Loss Function and Optimization
3. Evaluation Metrics
4. System Design and Implementation
5. Results and Discussion

For each section, the document explicitly states:

- What is already available in the current project.
- What is still missing and how to address it.
- Which parts can be reasonably omitted if your thesis is positioned as an applied system thesis.

---

## 1) Data

## 1.1 Data Collection

### 1.1.1 Data sources

The dataset is collected from construction material price announcement documents, covering multiple suppliers and categories. Input formats include:

- PDF (text-based and scan/image-based)
- Excel: xlsx, xls
- Word: docx, doc

### 1.1.2 Collection mechanism

The collection process is implemented as batch ingestion:

1. Recursively scan the root data directory.
2. Parse category code and category name from top-level folders.
3. Attach supplier metadata based on subfolder structure.
4. Filter supported file extensions.
5. Skip temporary/system/noise files.

### 1.1.3 Current collected dataset snapshot

Based on the latest extraction report:

- Total processed files: 176
- Successful files: 166
- Empty files: 10
- Error files: 0
- Total records: 7138
- Structured records: 7100
- Raw text records: 38

Records by file type:

- Excel: 2837
- PDF: 4298
- Word: 3

### 1.1.4 Completeness assessment

- Sufficient to write a complete Data Collection section (source, format, workflow, scale).
- Not yet fully normalized for publication time metadata (issue date/effective date) if strict time-series analysis is required.

Recommended extension:

- Add standardized fields such as `publication_period` and `effective_date` during metadata parsing.

---

## 1.2 Features

## 1.2.1 Main structured feature schema

The pipeline normalizes all records into a unified schema with metadata and domain fields.

Metadata fields:

- danh_muc_ma
- danh_muc
- nha_cung_cap
- file_nguon
- loai_file

Domain fields:

- stt
- nhom_vat_lieu
- ten_vat_lieu
- don_vi
- tieu_chuan_ky_thuat
- quy_cach
- nha_san_xuat
- xuat_xu
- dieu_kien_thuong_mai
- van_chuyen
- gia_chua_vat
- gia_co_vat
- ghi_chu

## 1.2.2 Features for RAG

- `chunk_text`: labeled textual serialization of record fields for embedding/retrieval.
- `chunk_id`: idempotent identifier generated from hash(`source_file`, `stt`, `ten_vat_lieu`, `quy_cach`, `nha_cung_cap`).

## 1.2.3 Features for analytics

- `effective_price` (prefer VAT-inclusive price, fallback to VAT-exclusive price)
- outlier flags (IQR/Z-score)
- frequency distributions by category, supplier, and file type

### 1.2.4 Completeness assessment

- Sufficient for an ETL + RAG-oriented feature section.
- If supervised model training is mandatory, feature vector design needs additional implementation.

---

## 1.3 Data Preprocessing

## 1.3.1 Format-specific preprocessing

Excel:

- Automatic header row detection via keyword sets.
- Column variant mapping to canonical schema.
- Footer/note/empty/sub-header filtering.

Text-based PDF:

- Table extraction with parser.
- Header detection via keyword matching.
- Column mapping and row-level filtering.

Scanned PDF:

- Scan detection by low text density + image presence.
- Gemini Vision as primary extractor.
- OCR fallback with image preprocessing (rotation, grayscale, contrast enhancement, sharpening).
- Raw text fallback to avoid data loss.

Word:

- Table extraction when tables are present.
- Paragraph fallback as raw text otherwise.

## 1.3.2 Record normalization

Text normalization:

- trim, whitespace normalization, ditto-symbol cleanup.

Price normalization:

- handle Vietnamese and mixed numeric formats.
- sanitize and normalize into analyzable numeric representation.

Unit normalization:

- map unit variants into standardized forms.

## 1.3.3 Robustness measures

- Separate raw records into dedicated QA output.
- Post-recovery using Gemini to re-parse noisy OCR text.
- Gemini result caching.
- Exponential backoff and model fallback under quota/rate limits.

## 1.3.4 Preprocessing for RAG ingestion

- Map Vietnamese CSV headers to stable internal keys.
- Parse price fields into number/null.
- Build one chunk per row.
- Batch upsert with split-retry on transient failures.

---

## 1.4 Feature Engineering

This project is primarily an applied ETL + RAG system, not a supervised model training pipeline.

## 1.4.1 Retrieval-focused feature engineering

1. Contextual serialization:

- Build semantically labeled `chunk_text` from structured fields.

2. Metadata enrichment:

- Include `category`, `supplier`, `origin`, `file_type` for filtering.

3. Idempotent identity:

- Stable `chunk_id` supports safe repeated upserts.

## 1.4.2 Analytics-oriented feature engineering

- `effective_price` for unified pricing analysis
- outlier labels via IQR/Z-score
- category/supplier distribution features

## 1.4.3 Optional supervised-learning extension

If required by your committee, include as future work:

- Text features: TF-IDF or sentence embeddings for material name/specification.
- Categorical encoding: category, supplier, origin.
- Numeric features: VAT-exclusive price, VAT-inclusive price, approximate VAT ratio.

---

## 2) Model Architecture

## 2.1 Overall architecture

The system has two layers:

1. ETL extraction layer:

- Rule-based parsing for structured documents.
- AI Vision/OCR for scanned documents.
- Multi-layer fallback for data preservation.

2. RAG question-answering layer:

- Chunk embedding into vector index.
- Retrieval plus optional price-based re-ranking.
- Guardrail-based grounded generation with citations.

### 2.1.1 API model names used in the current implementation

Models for scanned PDF extraction (Gemini Vision):

- Default: `gemini-2.5-flash-lite`
- Fallback chain under quota/rate-limit:
	- `gemini-2.0-flash-lite`
	- `gemini-2.5-flash`
	- `gemini-2.0-flash`

Models for RAG (Cloudflare Workers AI):

- Embedding model: `@cf/baai/bge-m3`
- Generation model (LLM): `@cf/meta/llama-3.1-8b-instruct-fast`

Configuration note:

- Embedding and LLM models are configurable via `EMBEDDING_MODEL` and `LLM_MODEL` environment variables.
- Gemini model selection is configurable in the extraction pipeline, with the current default tuned for stable free-tier usage.

## 2.2 Detailed flow architecture

ETL path:

Input files -> Scanner -> Type Router -> Extractors -> Post-recovery -> Normalizer -> CSV Exporter -> Report

RAG ingest path:

Consolidated CSV -> Row normalization -> Chunk builder -> Embedding -> Vector upsert

RAG query path:

User question -> Embedding -> Vector search -> Context builder -> Prompt builder -> LLM answer + citations + trace

## 2.3 Loss Function and Optimization

## 2.3.1 Current project reality

The current project does not train new models. It uses pretrained managed models for embedding, generation, and vision extraction.

Therefore:

- No internal training loss function is available.
- No internal training optimizer (SGD/Adam/etc.) is used.

Recommended thesis statement:

"This thesis does not perform model fine-tuning. Optimization is conducted at the algorithmic and system-operation levels."

## 2.3.2 Actual optimization strategies in the project

- Rate-limit control and exponential backoff
- Model fallback chain (Gemini: `gemini-2.5-flash-lite` -> `gemini-2.0-flash-lite` -> `gemini-2.5-flash` -> `gemini-2.0-flash`)
- Extraction caching
- Batch size tuning
- Recursive split-retry for ingest failures
- Dynamic topK and price-based re-ranking

## 2.3.3 If loss function must be included

Add as future work:

1. Supervised retrieval reranker: Binary Cross-Entropy.
2. Retrieval metric learning: Triplet Loss.
3. Extraction model training (if built): sequence labeling loss.

---

## 3) Evaluation Metrics

A three-layer evaluation is recommended: extraction, RAG quality, and system reliability.

## 3.1 ETL extraction metrics

Already available:

- File success rate:

$$
Success\ Rate = \frac{files\_success}{files\_total}
$$

- Structured ratio:

$$
Structured\ Ratio = \frac{records\_structured}{records\_total}
$$

- Raw ratio:

$$
Raw\ Ratio = \frac{records\_raw\_text}{records\_total}
$$

- File throughput:

$$
Throughput = \frac{files\_total}{elapsed\_seconds}
$$

Recommended additional metrics for stronger academic rigor:

- Field-level Precision/Recall/F1 on manually labeled samples.
- Record-level exact match rate.

## 3.2 RAG metrics

Based on the current guardrail/evaluation design:

- Retrieval hit rate@k: target >= 0.85
- Grounded answer rate: >= 0.90
- Hallucination rate: <= 0.10
- p95 retrieval latency: < 700ms
- p95 full answer latency: < 6s

Also recommended:

- Citation coverage rate
- Manual answer usefulness score (1-5 rubric)

## 3.3 System-level metrics

- API availability
- Ingest/query error rate
- Mean recovery time from quota/rate-limit events
- Cost per 1000 records or per 100 queries

### 3.4 What can be omitted

For an applied systems thesis, you may omit:

- training loss curves
- optimizer convergence plots

Condition:

- Explicitly state that no in-house fine-tuning was performed.

---

## 4) System Design and Implementation

## 4.1 Design principles

- Modular separation of concerns
- Fault-tolerant pipeline
- Idempotent ingestion
- Traceable and explainable query path

## 4.2 Components and technologies

ETL:

- Python
- openpyxl, xlrd
- pdfplumber
- python-docx
- pytesseract + pypdfium2
- google-genai SDK
- Gemini Vision API models: `gemini-2.5-flash-lite` (primary), `gemini-2.0-flash-lite`, `gemini-2.5-flash`, `gemini-2.0-flash`

RAG:

- Python ingest
- Cloudflare Worker API (TypeScript)
- Workers AI for embedding/generation
- Vectorize index
- Embedding model: `@cf/baai/bge-m3`
- Generation model: `@cf/meta/llama-3.1-8b-instruct-fast`

UI and operations:

- MVP web UI (chat + trace)
- smoke test scripts
- output reports and logs

## 4.3 Deployment workflow

1. Run ETL to generate consolidated CSV.
2. Deploy Worker and create vector index.
3. Run ingest to upsert vector records.
4. Query via API or MVP UI.
5. Monitor trace/citations for validation and debugging.

## 4.4 Reliability mechanisms

- Continue-on-error per file
- Retry/backoff for HTTP 429
- Multi-model fallback
- Cache by file/page
- Split-retry for ingest batches

## 4.5 Security and governance

- Bearer token protection for ingest endpoint
- Prompt guardrails for grounded responses
- Citation metadata for source traceability

## 4.6 Scalability roadmap

- Add publication-time metadata extraction
- Add data-quality rules engine
- Automate extraction/RAG benchmarking
- Add live monitoring dashboard

---

## 5) Results and Discussion

## 5.1 Quantitative results (current snapshot)

- files_total = 176
- files_success = 166
- files_empty = 10
- files_error = 0
- records_total = 7138
- records_structured = 7100
- records_raw_text = 38
- elapsed_seconds = 866.2

Derived indicators:

- File success rate:

$$
\frac{166}{176} \approx 94.32\%
$$

- Structured ratio:

$$
\frac{7100}{7138} \approx 99.47\%
$$

- Raw ratio:

$$
\frac{38}{7138} \approx 0.53\%
$$

- Throughput:

$$
\frac{176}{866.2} \approx 0.203\ file/s \approx 12.2\ file/min
$$

## 5.2 Discussion

Strengths:

1. Very high structured extraction ratio.
2. Zero file-level processing errors in the reported run.
3. Multi-layer fallback significantly reduces data loss risk.
4. Data quality is sufficient for practical RAG deployment.

Limitations:

1. Some empty files and a small raw-record subset still require manual QA.
2. No formal field-level benchmark against gold labels yet.
3. No finalized scored benchmark table for RAG on labeled QA sets yet.

## 5.3 Academic-strengthening plan

1. Build a 300-500 record manually labeled ground-truth set.
2. Compute field-level Precision/Recall/F1.
3. Build a 30-100 question RAG benchmark with reference answers.
4. Evaluate hit rate@k, grounded rate, and hallucination rate with clear rubric.

## 5.4 Recommended thesis discussion framing

Use three layers:

1. Operational performance: stable and fault-tolerant pipeline.
2. Data quality outcomes: high structured ratio, low raw ratio.
3. Scientific limitations: need stronger gold-label benchmarking for higher academic rigor.

---

## 6) Thesis-ready conclusion

- The ETL + RAG system is deployment-ready for applied use.
- The architecture is robust in operational reliability and data preservation.
- The main next step for stronger academic contribution is rigorous benchmark construction with ground truth.

---

## 7) Keep vs. omit guidance

Must keep:

1. Data collection, features, preprocessing, retrieval-oriented feature engineering.
2. ETL + RAG architecture and implementation.
3. Operational and quality metrics.
4. Quantitative results and evidence-based discussion.

Can be omitted (if no fine-tuning):

1. Internal training loss function section.
2. Optimizer convergence/training dynamics.

Condition:

- Explicitly position the thesis as System Engineering / Applied AI Integration.

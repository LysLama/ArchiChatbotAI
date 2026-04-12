# PHAN TICH CHI TIET TOAN BO DU AN EXTRACT_DATA

## 1. Muc tieu va pham vi du an

Du an gom 2 khoi chinh:

1. Khoi ETL trich xuat du lieu VLXD da dang dinh dang (Python, thu muc goc).
2. Khoi RAG tra cuu thong minh tren du lieu da tong hop (rag_vlxd).

Muc tieu tong the:

- Quet va trich xuat du lieu gia VLXD tu PDF/Excel/Word.
- Chuan hoa du lieu ve 1 schema thong nhat.
- Xuat CSV tong hop va theo danh muc.
- Xu ly cac truong hop PDF scan kho (Gemini Vision + OCR fallback + recovery).
- Cung cap API RAG de hoi dap theo ngu canh du lieu da trich xuat.

---

## 2. Ban do module va vai tro

### 2.1 ETL core (thu muc goc)

- main.py: bo dieu phoi toan bo pipeline (CLI + 4 phase).
- scanner.py: quet thu muc, nhan dien loai file, gan metadata danh muc/nha cung cap.
- excel_extractor.py: trich xuat bang tu xlsx/xls, auto detect header, map cot.
- pdf_extractor.py: trich xuat PDF text-based va scan-based.
- word_extractor.py: trich xuat bang/text tu docx/doc.
- gemini_extractor.py: Gemini Vision extraction, rate-limit control, model fallback, cache.
- post_recovery.py: parse lai raw OCR records thanh records co cau truc.
- normalizer.py: chuan hoa gia tri text/gia/don vi + dong bo schema.
- csv_exporter.py: xuat CSV UTF-8 BOM, chia theo danh muc, tao bao cao.
- recover_existing_csv.py: hau xu ly CSV da xuat, recover lai cac dong RAW/OCR.

### 2.2 RAG subproject (rag_vlxd)

- ingest/config.py: nap cau hinh ingest tu env.
- ingest/chunker.py: map cot CSV -> metadata, build chunk_text, tao chunk id.
- ingest/ingest_csv.py: doc CSV, tao chunks, push theo batch co co che split-retry.
- api/src/index.ts: Cloudflare Worker API (/health, /ingest, /query).
- contracts/*.json: schema contract cho ingest chunks va query.
- docs/*.md: architecture, runbook, guardrails, eval plan.
- smoke_test.ps1: kiem tra nhanh API va cac case query co/khong du lieu.
- mvp_ui/*: giao dien web 2 panel de chat + visualize trace pipeline truy van.

### 2.3 Notebook va bao cao

- vlxd_data_analyst_report.ipynb: notebook phan tich EDA, thong ke va visualization.
- REPORT_SUMMARIZE_QUY_TRINH_VLXD.md: bao cao tong hop quy trinh du lieu va ket qua.

### 2.4 Pham vi doc ma nguon trong tai lieu nay

- Da doc chi tiet cac module user code o root va rag_vlxd.
- Khong phan tich code ben trong .venv/site-packages vi do la dependency ben thu ba.
- Khong phan tich chi tiet tung file du lieu dau vao (PDF/Excel/Word goc) vi do la dataset, khong phai source code.

---

## 3. Luong xu ly ETL end-to-end

## 3.1 Tong quan theo phase (main.py)

Pipeline chay theo 4 phase:

1. Scan: quet thu muc du lieu dau vao.
2. Extract: trich xuat records theo tung file.
3. Export: tach structured/raw va xuat CSV.
4. Report: thong ke tong hop, log file trong, thoi gian chay.

Gia tri quan trong:

- RAW_MARKERS = [RAW TEXT], [OCR TEXT].
- Co the loc theo loai file qua CLI: only-excel/only-pdf/only-word.
- Co the bat/tat OCR va Gemini:
  - --no-ocr
  - --no-gemini

## 3.2 Luong dieu phoi file-level (process_file)

Pseudo flow:

1. Neu file_type = excel -> extract_excel.
2. Neu file_type = pdf -> extract_pdf(enable_ocr, use_gemini).
3. Neu file_type = word -> extract_word.
4. Neu pdf va dang dung gemini -> recover_raw_records de tach lai dong OCR dong chuoi.
5. normalize_records + bo sung metadata (danh muc, vendor, source file, loai file).
6. Tra ve danh sach records da normalize.

Thiet ke an toan:

- Moi file co try/except rieng.
- Loi 1 file khong lam dung toan pipeline.

---

## 4. Scanner algorithm (scanner.py)

## 4.1 Muc tieu

- Duyẹt cay thu muc du lieu VLXD.
- Parse danh muc tu ten folder cap 1 (vi du: 12. BE TONG NHUA NONG).
- Gan metadata cho moi file.

## 4.2 Cau truc du lieu

- FileInfo:
  - path, filename, extension, file_type
  - category_code, category_name
  - vendor_folder
  - file_size
- ScanResult:
  - files, skipped_files, errors
  - property loc theo loai file
  - summary thong ke tong quan + theo danh muc

## 4.3 Thuat toan chinh

1. Kiem tra thu muc goc ton tai.
2. Duyet tung folder cap 1 (danh muc).
3. parse_category_from_path bang regex:
   - pattern: so + dau cham + ten
   - output: (ma_danh_muc, ten_danh_muc)
4. os.walk de duyet de quy ben trong danh muc.
5. Xac dinh vendor_folder:
   - neu o ngay root danh muc -> vendor = ten folder danh muc.
   - neu o sau -> vendor = thu muc con cap dau.
6. should_skip_file:
   - bo qua thumbs.db, desktop.ini, prefix ~$... , extension tmp/db/ini/lnk.
7. get_file_type:
   - excel: xlsx/xls
   - pdf: pdf
   - word: doc/docx
8. Tao FileInfo va dua vao ScanResult.files.

Do phuc tap:

- Thoi gian: O(N) theo so file trong cay thu muc.
- Bo nho: O(N) de giu inventory file.

---

## 5. Excel extraction algorithm (excel_extractor.py)

## 5.1 Muc tieu

- Ho tro xlsx (openpyxl) va xls (xlrd).
- Tu dong tim dong header va map cot ve schema chuan.
- Lay records data, bo qua ghi chu/footer/sub-header.

## 5.2 Co che detect header

- Quet toi da 20 dong dau.
- Header row la dong co >= 2 tu khoa trong HEADER_KEYWORDS:
  - stt, nhom vat lieu, ten vat lieu, don vi, ma hieu.

## 5.3 Co che map cot

- Dung COLUMN_MAPPING (nhieu bien the ten cot).
- Neu chua tim thay cot gia o header:
  - kiem tra dong ngay duoi header,
  - bat cot co dau hieu khu vuc/TP/HCM de gan gia_chua_vat.

## 5.4 Quy tac loc data row

- Bo qua dong ghi chu/footer (ghi chu, noi nhan, luu, thu truong, ...).
- Bo qua dong trong.
- Bo qua sub-header dang [1], [2], ...
- Chi giu row co ten_vat_lieu.

## 5.5 Ho tro 2 dinh dang Excel

- Format MDU (mau phu luc co cot danh dau [1], [2], ...).
- Format bang gia doanh nghiep nhieu sheet.
- Skip cac sheet phi bang gia (thong tin chung/tinh/huyen/thong so...).

Do phuc tap:

- Theo tung sheet: O(R x C).
- Tong file: tong theo tong so o doc thuc te.

---

## 6. PDF extraction algorithm (pdf_extractor.py)

## 6.1 Muc tieu

- Uu tien trich bang truc tiep neu PDF text-based.
- Neu scan PDF -> dung Gemini Vision (uu tien) -> OCR fallback.
- Neu that bai -> luu raw text de khong mat du lieu.

## 6.2 Nhan dien scan PDF

is_scan_pdf:

1. Mo trang dau bang pdfplumber.
2. extract_text + dem images.
3. Neu text < 50 ky tu va co image -> danh dau scan.

## 6.3 Nhan dien va parse bang text-based

- extract_tables_from_pdf:
  - Duyet tat ca pages -> page.extract_tables().
  - Tim header row bang is_price_table_header (>=2 keywords).
  - map_columns_from_header.
  - Duyet data rows:
    - bo qua dong trong,
    - bo qua dong sub header/ghi chu,
    - tao record theo col_map,
    - giu row co ten_vat_lieu.

## 6.4 Nhanh OCR fallback

Khi khong dung duoc Gemini hoac Gemini bi rate-limit:

1. Render tung trang bang pypdfium2.
2. preprocess_image_for_ocr:
   - auto rotate neu nam ngang,
   - grayscale,
   - tang contrast,
   - sharpen.
3. pytesseract OCR (vie+eng).
4. is_readable_ocr_text:
   - nguong do doc duoc dua tren alpha_ratio va so tu co nghia.
5. Neu trang kho doc -> retry scale cao hon.
6. Ket qua OCR duoc dong goi dang raw record [OCR TEXT].

## 6.5 Fallback cuoi

- Neu text-based ma khong parse duoc bang:
  - extract_text_from_pdf,
  - luu record [RAW TEXT].
- Neu scan ma khong co Gemini/OCR:
  - luu record [SCAN - CAN GEMINI/OCR].

---

## 7. Gemini algorithm chi tiet (gemini_extractor.py)

Day la module quan trong nhat cho PDF scan.

## 7.1 Khoi tao client

- Load GEMINI_API_KEY tu env/.env.
- Dung SDK moi google-genai.
- init_gemini tra ve True/False.

## 7.2 Cache strategy

- Cache dir: .gemini_cache.
- Cache key = md5(filepath + page_nums + file_mtime).
- Co get/set cache de tranh goi lai API khi chay lai.

Tac dung:

- Tiet kiem quota free-tier.
- Tang toc lan chay tiep theo.

## 7.3 Rate-limit va quota management

Co 4 lop bao ve:

1. MIN_REQUEST_INTERVAL = 12s giua 2 requests.
2. _consecutive_429_count de exponential backoff.
3. Quota theo ngay cho tung model (_daily_requests).
4. MODEL_FALLBACK_CHAIN khi model hien tai exhausted.

Fallback chain:

1. gemini-2.5-flash-lite
2. gemini-2.0-flash-lite
3. gemini-2.5-flash
4. gemini-2.0-flash

## 7.4 Batch extraction

extract_pdf_with_gemini:

1. Kiem tra cache all-page.
2. Render toan bo pages -> PIL images.
3. Chia batch pages_per_request (mac dinh 5).
4. Goi extract_tables_with_gemini cho tung batch.
5. Gan metadata _source=gemini, _pages.
6. Neu gap RateLimitExhausted:
   - giu partial results,
   - save cache partial,
   - cho phep run lai de tiep tuc.

## 7.5 JSON parsing robustness

_parse_gemini_response xu ly nhieu tinh huong:

1. JSON dung chuan.
2. JSON trong markdown code block.
3. JSON bi text thua truoc/sau.
4. JSON truncated (cat response giua chung):
   - cat toi } cuoi,
   - dong array lai,
   - parse phan hop le.
5. Parse tung object rieng le neu array fail.

=> Muc tieu: toi da kha nang cuu du lieu tu response AI khong hoan hao.

## 7.6 OCR text recovery

extract_records_from_ocr_text:

- Dung prompt recovery rieng cho text OCR nhieu nhieu.
- Bo noise hanh chinh, chi lay dong co vat lieu/don vi/gia.
- Tra JSON records co cau truc.
- Duoc goi boi post_recovery.py va recover_existing_csv.py.

---

## 8. Word extraction algorithm (word_extractor.py)

## 8.1 Docx path

1. Mo file bang python-docx.
2. Duyet tat ca tables.
3. Tim header row (>=2 keywords).
4. map_columns.
5. Duyet data rows, bo qua ghi chu/sub-header.
6. Neu khong co bang -> fallback paragraphs thanh [RAW TEXT].

## 8.2 Doc path

- Thu Document API (co the thanh cong voi mot so file).
- Neu fail -> thu antiword subprocess.
- Neu van fail -> warning, tra rong.

---

## 9. Post-recovery va hau xu ly CSV

## 9.1 post_recovery.py (trong pipeline)

- Input: danh sach records da extract tu 1 PDF.
- Tim raw record qua:
  - _type == raw_text, hoac ten_vat_lieu bat dau [OCR TEXT]/[RAW TEXT]/[SCAN -].
- Neu ghi_chu du dai (>120): goi extract_records_from_ocr_text.
- sanitize recovered records:
  - chi giu record co ten hoac gia,
  - loai record qua rong/qua ngan.
- Neu recover thanh cong -> thay raw record bang batch recovered.
- Neu fail -> giu raw record cu.

## 9.2 recover_existing_csv.py (ngoai pipeline)

Dung khi da co CSV output truoc do:

1. Mo CSV va tim dong raw.
2. Recover lai tu cot Ghi chu.
3. Chuyen recovered fields vao cot tieng Viet dung schema CSV.
4. Backup file .bak lan dau.
5. Ghi de file CSV.

Co co che split-retry implicit thong qua gemini_extractor va reset counter 429 moi file.

---

## 10. Normalization algorithm (normalizer.py)

## 10.1 Chuan hoa text

- clean_text:
  - strip,
  - gom khoang trang,
  - loai ditto marks " va symbol tuong tu.

## 10.2 Chuan hoa don vi

- clean_unit map cac bien the ve don vi chuan:
  - d/kg -> dong/kg
  - m -> met
  - ...

## 10.3 Chuan hoa gia

clean_price xu ly nhieu format:

1. Loai bo ky tu khong hop le, giu so/dau cham/dau phay/dau tru.
2. Thu parse float nhanh.
3. Xu ly format ngan nghin VN:
   - 1.166.666 -> 1166666
4. Xu ly format mixed:
   - 1.166.666,67 -> 1166666.67
5. Lam tron so thap phan hop ly.

## 10.4 Dong bo schema

normalize_record tao output schema thong nhat:

- metadata: danh_muc_ma, danh_muc, nha_cung_cap, file_nguon, loai_file
- data fields: stt, ten_vat_lieu, don_vi, gia_chua_vat, gia_co_vat, ...

normalize_records:

- giu raw records de xuat file raw rieng va de QA.
- voi structured records: chi giu dong co ten_vat_lieu.

---

## 11. CSV export/report algorithm (csv_exporter.py)

## 11.1 Export CSV

- encoding utf-8-sig de Excel mo dung TV.
- thu tu cot co dinh (CSV_COLUMNS).
- tao folder output neu chua co.

## 11.2 Export theo danh muc

- group records theo truong danh_muc.
- sanitize ten file an toan (loai / \\ : * ...).
- moi danh muc 1 file CSV.

## 11.3 Report

generate_report thong ke:

- tong so records.
- so record theo danh muc.
- so record theo loai file.
- processing_stats (files_total/success/empty/error/elapsed...).
- canh bao so records raw text.

---

## 12. CLI va van hanh (main.py)

Thong so quan trong:

- --data-dir / -d
- --output-dir / -o
- --split-by-category / -s
- --only-excel | --only-pdf | --only-word
- --no-ocr
- --no-gemini
- --gemini-model
- --verbose / -v

Logging:

- Console + file extraction.log.
- Muc do INFO/DEBUG theo --verbose.

Thong ke runtime:

- files_success/empty.
- records_structured/raw.
- elapsed_seconds.

---

## 13. Luong du lieu RAG (rag_vlxd) end-to-end

## 13.1 Ingest local (Python)

Quy trinh ingest_csv.py:

1. load_config tu env:
   - RAG_API_BASE_URL
   - RAG_API_TOKEN
   - RAG_BATCH_SIZE
   - RAG_TIMEOUT_SECONDS
2. read_csv tu vlxd_tong_hop.csv (uu tien utf-8-sig).
3. Moi dong -> row_to_chunk:
   - normalize_row
   - make_chunk_id
   - build_chunk_text
4. Chia batches.
5. push_with_split:
   - post /ingest,
   - neu 5xx/request exception thi chia doi batch de retry de quy,
   - isolate record loi toi muc 1 item.

Uu diem:

- Co kha nang phuc hoi khi loi tam thoi.
- Giu ingest idempotent nho chunk id on dinh.

## 13.2 Chunking va idempotency (chunker.py)

- CSV_TO_INTERNAL map cot tieng Viet -> key noi bo.
- normalize_row:
  - parse gia ve number/null,
  - stt ve int/null,
  - text ve string clean.
- build_chunk_text tao ban mo ta co nhan tung truong.
- make_chunk_id:
  - sha256(source_file|stt|ten_vat_lieu|quy_cach|nha_cung_cap)
  - id: vlxd-<24 chars>

=> Cung 1 dong du lieu se tao cung id => upsert an toan.

## 13.3 API Worker (Cloudflare)

### /health

- Tra {ok: true, service: rag-vlxd-api}

### /ingest (co auth token)

1. Kiem tra Bearer token.
2. Validate chunks.
3. embedText tren toan bo chunk.text.
4. Kiem tra so vector = so chunks.
5. sanitize metadata (gioi han do dai string).
6. upsert Vectorize records.
7. Tra so luong upserted.

### /query

Input:

- question, topK, filters, debug, sortBy, priceField.

Flow chi tiet:

1. parse topK trong [1..MAX_TOP_K].
2. inferSortMode:
   - relevance (mac dinh),
   - price_asc / price_desc (tu tu khoa top + gia + thap/cao).
3. Chay dual-path song song:
   - giu nguyen original question,
   - embed question de truy van vector.
4. Vector search voi retrievalTopK:
   - neu relevance -> retrievalTopK = topK
   - neu sort theo gia -> retrievalTopK mo rong (toi da 50)
5. Neu sort theo gia:
   - parse gia,
   - re-rank theo asc/desc,
   - bo sung candidate semantic neu thieu topK.
6. build context tu selected matches.
7. Tao prompt guardrail:
   - chi dua tren context,
   - neu thieu du lieu phai noi ro,
   - uu tien TV ngan gon co can cu.
8. Goi LLM tra loi.
9. Tra answer + citations + trace chi tiet.

Trace co:

- thong tin encoder,
- retrieval config,
- vector preview,
- context preview,
- generation prompt preview.

## 13.4 MVP UI (rag_vlxd/mvp_ui)

UI gom 2 panel:

1. Chat panel:
   - Nhap question + topK + API Base URL.
   - Goi POST /query voi debug=true.
2. Trace panel:
   - Render 6 stage:
     - input,
     - direct LLM,
     - encoder,
     - vector DB,
     - context builder,
     - final LLM.

Thuat toan UI (app.js):

1. setLoadingStages ngay khi submit de hien trang thai cho tung buoc.
2. Gui request /query.
3. Neu thanh cong:
   - append answer,
   - append thong tin so citations,
   - renderTrace tu truong trace API tra ve.
4. Neu loi:
   - append thong bao loi,
   - cap nhat stage cuoi voi error.

Gia tri:

- Minh hoa duong di du lieu tu cau hoi den cau tra loi.
- Huu ich cho debug retrieval/generation va demo nghiep vu.

---

## 13.5 Notebook phan tich (vlxd_data_analyst_report.ipynb)

Quan sat cau truc notebook:

- Notebook gom nhieu cell markdown + code theo flow EDA/reporting.
- Co output da luu san trong mot so code cell (bang/plot/image).
- Trong kernel hien tai, cell dang o trang thai "chua execute" (co output restore tu file).

Vai tro trong kien truc:

- Tang phan tich hau ETL: chat luong du lieu, thong ke, visualization, ket luan nghiep vu.
- Khong tham gia trich xuat runtime pipeline (khong anh huong job ETL khi chay main.py).

---

## 14. Contracts va rao chan chat luong

## 14.1 Contract ingest chunk

chunk.schema.json quy dinh:

- id, text, metadata la bat buoc.
- metadata bat buoc ten_vat_lieu, nhom_vat_lieu, nha_cung_cap, source_file, loai_file.
- gia cho phep number/null.

## 14.2 Contract query

query.schema.json:

- question bat buoc.
- topK [1..20].
- filters allow-list field.
- sortBy: relevance|price_asc|price_desc.
- priceField: gia_chua_vat|gia_co_vat.

## 14.3 Guardrails

Theo docs:

- Chi tra loi dua context.
- Context yeu thi bao thieu du lieu.
- Uu tien co citation metadata.
- Danh gia qua metrics: hit@k, grounded rate, hallucination rate, latency.

---

## 15. Dac tinh kien truc va quyet dinh ky thuat

## 15.1 Tai sao ETL nay on dinh voi du lieu thuc te

1. Hybrid extractor:
   - Rule-based cho data structured.
   - AI/OCR cho scan.
2. Multi-fallback:
   - Gemini -> OCR -> raw text.
3. Khong mat du lieu:
   - that bai parse bang van giu raw de kiem duyet.
4. Tinh ben bi operational:
   - cache + backoff + model fallback + continue-on-error.

## 15.2 Tai sao RAG nay phu hop bai toan VLXD

1. Metadata-rich chunk text giup retrieval co nghia.
2. Idempotent ingest, cap nhat an toan.
3. Query co filters + sort gia + citation.
4. Co trace de audit duong di cau hoi -> retrieval -> generation.

---

## 16. Cac luong xu ly quan trong (sequence tom tat)

## 16.1 Sequence ETL

1. scan_directory -> FileInfo[]
2. loop FileInfo:
   - extract_(excel|pdf|word)
   - post_recovery (neu pdf + gemini)
   - normalize_records
3. Tach structured/raw
4. export_to_csv hoac export_by_category
5. export raw CSV (neu co)
6. generate_report + files_empty

## 16.2 Sequence PDF scan kho

1. extract_tables_from_pdf fail
2. is_scan_pdf = true
3. try Gemini batch
4. neu 429/quota -> model fallback/backoff
5. neu fail -> OCR fallback
6. neu OCR van kem -> [OCR TEXT]
7. post_recovery parse lai

## 16.3 Sequence RAG query

1. user question
2. embed question
3. vector query (+ filter)
4. re-rank (neu top gia)
5. build context
6. LLM answer with guardrails
7. return citations + trace

---

## 17. Rui ro hien tai va diem can cai tien

1. Prompt extraction du manh nhung van phu thuoc chat luong scan.
2. Gia tri numeric co the khong dong nhat don vi (can them layer chuan hoa don vi nang cao).
3. recover_existing_csv ghi de file truc tiep; da co .bak nhung nen them che do output file moi.
4. RAG currently chunk per row; voi cau hoi tong hop phuc tap co the can chunk summary theo nha cung cap/danh muc.
5. Can bo sung automated tests cho parser edge cases (header bien the, merged cell, malformed OCR JSON).

---

## 18. Huong dan van hanh de xuat (an toan, it loi)

1. Chay ETL theo tung nhom:
   - only-pdf truoc,
   - sau do only-excel,
   - cuoi cung only-word.
2. Khong bat verbose khi chay full de giam noise.
3. Khi gap quota Gemini:
   - dung chay,
   - chay lai sau, cache se giup tiep tuc.
4. Sau ETL:
   - kiem tra bao_cao.txt,
   - soat vlxd_raw_text.csv,
   - neu can, chay recover_existing_csv.
5. Truoc khi ingest RAG:
   - dam bao vlxd_tong_hop.csv la ban moi nhat.

---

## 19. Ket luan

Du an hien tai da dat muc do hoan chinh cao ca ve ky thuat ETL va he thong tra cuu RAG:

- ETL module hoa ro rang, co fallback sau, bao toan du lieu va chiu loi tot.
- Xu ly PDF scan la diem manh nho ket hop Gemini + OCR + post-recovery.
- RAG pipeline co tinh operational (ingest idempotent, query co filter/sort/citation/trace).

Ve mat thuat toan, cac diem cot loi da duoc trien khai dung huong cho bai toan du lieu hanh chinh-thuong mai khong dong nhat:

- rule-based parsing,
- robust JSON recovery,
- adaptive rate-limit handling,
- semantic retrieval co re-ranking theo nghiep vu gia.

Tai lieu nay co the dung lam ban thiet ke ky thuat chi tiet (technical baseline) cho cac dot nang cap tiep theo.

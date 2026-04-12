# NỘI DUNG LUẬN VĂN ĐỀ XUẤT CHI TIẾT

Tài liệu này tổng hợp theo đúng các mục bạn yêu cầu:

1. Data: Data Collection, Features, Data Preprocessing, Feature Engineering
2. Model Architecture: Architecture, Loss Function and Optimization
3. Evaluation Metrics
4. System Design and Implementation
5. Results and Discussion

Ngoài ra, mỗi mục đều nêu rõ:

- Thông tin nào đã có đủ trong dự án hiện tại.
- Thông tin nào chưa đủ và cách đề xuất xử lý.
- Mục nào có thể bỏ qua hợp lý nếu định hướng luận văn là hệ thống ứng dụng.

---

## 1) Data

## 1.1 Data Collection

### 1.1.1 Nguồn dữ liệu

Dữ liệu được thu thập từ bộ hồ sơ công bố giá vật liệu xây dựng (VLXD), gồm nhiều nhà cung cấp và nhiều danh mục vật liệu. Định dạng đầu vào bao gồm:

- PDF (text-based và scan/image-based)
- Excel: xlsx, xls
- Word: docx, doc

### 1.1.2 Cơ chế thu thập

Quy trình thu thập theo dạng batch ingestion:

1. Quét cây thư mục dữ liệu gốc.
2. Parse mã danh mục và tên danh mục từ thư mục cấp 1.
3. Gán metadata nhà cung cấp theo cấu trúc thư mục con.
4. Lọc file hợp lệ theo phần mở rộng.
5. Bỏ qua file rác/file tạm/file hệ thống.

### 1.1.3 Kết quả thu thập hiện có

Theo báo cáo extraction hiện tại:

- Tổng số file xử lý: 176
- File thành công: 166
- File trống: 10
- File lỗi: 0
- Tổng records: 7138
- Structured records: 7100
- Raw text records: 38

Phân bố records theo loại file:

- Excel: 2837
- PDF: 4298
- Word: 3

### 1.1.4 Đánh giá mức độ đầy đủ

- Đã đủ để viết chương Data Collection một cách đầy đủ (nguồn, định dạng, quy trình, quy mô).
- Chưa có đầy đủ metadata thời gian chuẩn hóa theo từng tài liệu (ngày/đợt công bố) nếu muốn nghiên cứu chuỗi thời gian nghiêm ngặt.

Đề xuất bổ sung nếu cần:

- Thêm cột `ky_cong_bo`, `ngay_hieu_luc` tại bước parser metadata.

---

## 1.2 Features

## 1.2.1 Feature schema chính (structured output)

Hệ thống chuẩn hóa về schema thống nhất, gồm metadata và trường nghiệp vụ.

Nhóm metadata:

- danh_muc_ma
- danh_muc
- nha_cung_cap
- file_nguon
- loai_file

Nhóm nghiệp vụ:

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

## 1.2.2 Feature phục vụ RAG

- `chunk_text`: chuỗi có nhãn từ nhiều trường để phục vụ embedding/retrieval.
- `chunk_id`: định danh idempotent từ hash của `source_file`, `stt`, `ten_vat_lieu`, `quy_cach`, `nha_cung_cap`.

## 1.2.3 Feature cho phân tích dữ liệu

- `gia_hieu_dung` (ưu tiên `gia_co_vat`, fallback `gia_chua_vat`)
- cờ outlier theo IQR/Z-score
- thống kê tần suất theo danh mục, nhà cung cấp, loại file

### 1.2.4 Đánh giá mức độ đầy đủ

- Đã đủ cho phần Features theo hướng hệ thống ETL + RAG.
- Nếu hội đồng yêu cầu feature vector cho supervised training thì hiện tại chưa triển khai theo hướng đó.

---

## 1.3 Data Preprocessing

## 1.3.1 Tiền xử lý theo loại tài liệu

Excel:

- Tự động phát hiện header row bằng tập từ khóa.
- Mapping các biến thể tên cột về schema chuẩn.
- Bỏ footer, note, dòng rỗng, sub-header.

PDF text-based:

- Trích bảng trực tiếp bằng parser.
- Detect header theo keyword matching.
- Map cột và lọc dòng dữ liệu hợp lệ.

PDF scan:

- Nhận diện scan theo mật độ text và sự hiện diện ảnh.
- Ưu tiên Gemini Vision.
- OCR fallback (xoay ảnh, grayscale, tăng tương phản, sharpen).
- Nếu vẫn không parse được bảng thì lưu raw text để không mất dữ liệu.

Word:

- Trích bảng nếu có.
- Nếu không có bảng, fallback paragraph text dạng raw.

## 1.3.2 Chuẩn hóa bản ghi

Text cleaning:

- strip, chuẩn hóa khoảng trắng, loại ký tự ditto.

Giá cleaning:

- xử lý định dạng số Việt Nam và mixed.
- làm sạch ký tự và chuẩn hóa về dạng số có thể phân tích.

Đơn vị cleaning:

- map các biến thể về chuẩn thống nhất.

## 1.3.3 Robustness trong tiền xử lý

- Tách raw records ra file riêng để QA.
- Post-recovery dùng Gemini để parse lại OCR text bị dồn chuỗi.
- Cache kết quả Gemini.
- Backoff + model fallback khi gặp quota/rate limit.

## 1.3.4 Chuẩn bị dữ liệu cho RAG

- Map cột tiếng Việt sang key nội bộ ổn định.
- Parse trường giá sang number hoặc null.
- Chunk theo từng dòng dữ liệu.
- Upsert theo batch có split-retry khi lỗi tạm thời.

---

## 1.4 Feature Engineering

Dự án thiên về hệ thống ứng dụng ETL + RAG, không phải bài toán huấn luyện supervised model thuần túy.

## 1.4.1 Feature engineering cho retrieval

1. Contextual serialization:

- Tạo `chunk_text` có nhãn ngữ nghĩa cho từng trường.

2. Metadata enrichment:

- Bổ sung `danh_muc`, `nha_cung_cap`, `xuat_xu`, `loai_file` để filter retrieval.

3. Idempotent identity:

- `chunk_id` ổn định giúp upsert lặp an toàn.

## 1.4.2 Feature engineering cho phân tích

- `gia_hieu_dung` để thống nhất trường giá.
- cờ outlier theo IQR/Z-score.
- thống kê phân bố theo nhóm.

## 1.4.3 Nếu cần theo hướng học máy có giám sát

Có thể bổ sung ở phần mở rộng:

- Text feature: TF-IDF hoặc sentence embedding cho `ten_vat_lieu`, `quy_cach`.
- Categorical encoding: `danh_muc`, `nha_cung_cap`, `xuat_xu`.
- Numeric feature: `gia_chua_vat`, `gia_co_vat`, tỷ lệ VAT xấp xỉ.

---

## 2) Model Architecture

## 2.1 Kiến trúc tổng thể

Kiến trúc gồm 2 tầng:

1. ETL extraction layer:

- Rule-based parser cho tài liệu structured.
- AI Vision/OCR cho tài liệu scan.
- Multi-fallback để bảo toàn dữ liệu.

2. RAG question-answering layer:

- Embedding chunks vào vector index.
- Retrieval + (tuỳ chọn) re-rank theo giá.
- LLM generation có guardrails và citation.

### 2.1.1 Danh sách model API được sử dụng thực tế

Model cho trích xuất PDF scan (Gemini Vision):

- Mặc định: `gemini-2.5-flash-lite`
- Fallback chain khi gặp quota/rate limit:
	- `gemini-2.0-flash-lite`
	- `gemini-2.5-flash`
	- `gemini-2.0-flash`

Model cho RAG (Cloudflare Workers AI):

- Embedding model: `@cf/baai/bge-m3`
- Generation model (LLM): `@cf/meta/llama-3.1-8b-instruct-fast`

Lưu ý cấu hình:

- Embedding và LLM có thể thay qua biến môi trường `EMBEDDING_MODEL`, `LLM_MODEL` trong Worker.
- Gemini model có thể thay qua tham số chạy và cấu hình trong pipeline, nhưng cấu hình mặc định hiện tại ưu tiên free-tier ổn định.

## 2.2 Luồng kiến trúc chi tiết

ETL path:

Input files -> Scanner -> Type Router -> Extractors -> Post-recovery -> Normalizer -> CSV Exporter -> Report

RAG ingest path:

CSV tổng hợp -> Row normalization -> Chunk builder -> Embedding -> Vector upsert

RAG query path:

User question -> Embedding -> Vector search -> Context builder -> Prompt builder -> LLM answer + citations + trace

## 2.3 Loss Function và Optimization

## 2.3.1 Thực trạng dự án hiện tại

Dự án hiện tại không huấn luyện mô hình mới. Hệ thống sử dụng model pretrained từ dịch vụ ngoài (embedding, LLM, vision).

Vì vậy:

- Không có loss function huấn luyện nội bộ để báo cáo.
- Không có optimizer training (SGD/Adam/...) trong mã nguồn hiện tại.

Bạn có thể ghi trong luận văn:

"Đề tài không thực hiện fine-tuning mô hình. Trọng tâm tối ưu nằm ở thiết kế thuật toán xử lý dữ liệu và tối ưu vận hành hệ thống."

## 2.3.2 Các điểm tối ưu thực tế đang dùng

- Rate-limit control + exponential backoff
- Model fallback chain (Gemini: `gemini-2.5-flash-lite` -> `gemini-2.0-flash-lite` -> `gemini-2.5-flash` -> `gemini-2.0-flash`)
- Cache extraction
- Batch size tuning
- Split-retry khi ingest gặp lỗi server
- Dynamic topK và re-rank theo giá cho truy vấn top giá

## 2.3.3 Nếu hội đồng yêu cầu phần loss function

Đề xuất mục Future Work:

1. Retrieval reranker supervised: Binary Cross-Entropy.
2. Metric learning cho retrieval: Triplet Loss.
3. Extraction model (nếu huấn luyện parser riêng): sequence labeling loss.

---

## 3) Evaluation Metrics

Nên trình bày theo 3 lớp: extraction, RAG, system.

## 3.1 Metrics cho extraction ETL

Các metric đã có sẵn:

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

- Throughput theo file:

$$
Throughput = \frac{files\_total}{elapsed\_seconds}
$$

Metrics nên bổ sung nếu muốn học thuật hơn:

- Field-level Precision/Recall/F1 trên tập gán nhãn thủ công.
- Record-level exact match rate.

## 3.2 Metrics cho RAG

Theo tài liệu guardrails/evaluation:

- Retrieval hit rate@k: mục tiêu >= 0.85
- Grounded answer rate: >= 0.90
- Hallucination rate: <= 0.10
- p95 retrieval latency: < 700ms
- p95 full answer latency: < 6s

Nên bổ sung:

- Citation coverage rate
- Manual usefulness score (thang 1-5)

## 3.3 Metrics cho hệ thống

- API availability
- Error rate ingest/query
- Mean time to recover khi gặp quota/rate-limit
- Cost per 1000 records hoặc cost per 100 queries

### 3.4 Mục có thể bỏ qua hợp lý

Nếu luận văn theo hướng hệ thống ứng dụng, có thể bỏ:

- training loss curves
- optimizer convergence plots

Với điều kiện nêu rõ là không có fine-tuning nội bộ.

---

## 4) System Design and Implementation

## 4.1 Nguyên tắc thiết kế

- Modular theo trách nhiệm đơn lẻ
- Fault-tolerant pipeline
- Idempotent ingest
- Traceable và explainable query pipeline

## 4.2 Thành phần và công nghệ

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
- Workers AI (embedding + generation)
- Vectorize index
- Embedding model: `@cf/baai/bge-m3`
- Generation model: `@cf/meta/llama-3.1-8b-instruct-fast`

UI và vận hành:

- MVP web UI cho chat + trace
- smoke test script
- báo cáo/log trong output

## 4.3 Quy trình triển khai

1. Chạy ETL tạo CSV tổng hợp.
2. Deploy Worker và tạo vector index.
3. Chạy ingest để đẩy dữ liệu vào vector DB.
4. Truy vấn qua API hoặc UI.
5. Theo dõi trace/citation để debug.

## 4.4 Reliability mechanisms

- Continue-on-error theo từng file
- Retry/backoff khi gặp 429
- Model fallback chain
- Cache theo file/page
- Split-retry batch ingest

## 4.5 Bảo mật và governance

- Endpoint ingest bảo vệ bằng Bearer token
- Prompt guardrails chống trả lời vượt ngữ cảnh
- Citation metadata để truy vết nguồn

## 4.6 Khả năng mở rộng

- Bổ sung metadata thời gian công bố
- Thêm data-quality rules engine
- Tự động benchmark extraction/RAG
- Dashboard giám sát metric vận hành

---

## 5) Results and Discussion

## 5.1 Kết quả định lượng hiện có

Theo snapshot báo cáo extraction:

- files_total = 176
- files_success = 166
- files_empty = 10
- files_error = 0
- records_total = 7138
- records_structured = 7100
- records_raw_text = 38
- elapsed_seconds = 866.2

Chỉ số tính nhanh:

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
\frac{176}{866.2} \approx 0.203\ file/s \approx 12.2\ file/phut
$$

## 5.2 Thảo luận

Điểm mạnh:

1. Tỷ lệ structured rất cao.
2. Không có file lỗi trong lần chạy ghi nhận.
3. Fallback nhiều lớp giúp không mất dữ liệu.
4. Dữ liệu đủ để phục vụ bài toán RAG thực tế.

Hạn chế:

1. Vẫn còn file trống và một phần nhỏ raw records cần QA thủ công.
2. Chưa có benchmark field-level với ground truth chuẩn.
3. Chưa có bảng điểm chính thức cho RAG trên bộ câu hỏi gán nhãn.

## 5.3 Hướng cải thiện theo chuẩn học thuật

1. Tạo tập ground truth 300-500 records đa danh mục.
2. Đo Precision/Recall/F1 theo từng trường.
3. Tạo bộ 30-100 câu hỏi RAG có đáp án tham chiếu.
4. Chấm retrieval hit rate, grounded rate, hallucination rate theo rubric.

## 5.4 Cách viết Discussion trong luận văn

Nên chia thành 3 nhóm:

1. Operational performance: hệ thống chạy ổn định và chịu lỗi tốt.
2. Data quality outcomes: structured ratio cao, raw ratio thấp.
3. Scientific limitations: cần benchmark gán nhãn để kết luận học thuật mạnh hơn.

---

## 6) Kết luận sử dụng trong luận văn

- Hệ thống ETL + RAG đã đạt mức sẵn sàng triển khai ứng dụng.
- Thiết kế hiện tại mạnh về độ bền vận hành và khả năng bảo toàn dữ liệu.
- Điểm cần nâng cấp để tăng sức nặng học thuật là benchmark định lượng có ground truth.

---

## 7) Phân loại nội dung nên giữ và có thể lược bỏ

Nên giữ:

1. Data collection, features, preprocessing, feature engineering (retrieval-focused).
2. Kiến trúc ETL + RAG.
3. Evaluation metrics vận hành + chất lượng extraction/RAG.
4. Results định lượng thực tế + discussion hạn chế.

Có thể lược bỏ (nếu không fine-tune):

1. Loss function huấn luyện nội bộ.
2. Optimizer convergence và training curves.

Điều kiện:

- Ghi rõ đề tài thuộc nhóm System Engineering/Applied AI Integration.

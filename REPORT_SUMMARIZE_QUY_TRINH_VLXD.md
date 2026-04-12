# Báo cáo tổng hợp quy trình dữ liệu VLXD

## 1) Thông tin chung

- **Mục tiêu**: tổng hợp đầy đủ quy trình thu thập, trích xuất, chuẩn hóa, phân tích và trực quan hóa dữ liệu giá VLXD để phục vụ tái sử dụng về sau.
- **Nguồn dữ liệu chính thức**:  
  [Sở Xây dựng TP.HCM - Công bố giá VLXD](https://soxaydung.hochiminhcity.gov.vn/vat-lieu-xay-dung/cong-bo-gia-vat-lieu-xay-dung)
- **Dữ liệu nội bộ đã xử lý**:
  - `output/vlxd_tong_hop.csv`
  - `output/theo_danh_muc/*.csv`
  - `output/vlxd_raw_text.csv`
  - `output/bao_cao.txt`
  - `vlxd_data_analyst_report.ipynb`

---

## 2) Tổng hợp từ README và hiện trạng hệ thống

Theo `README.md`, pipeline đã hoàn thiện theo kiến trúc module:

- `scanner.py`: quét thư mục, nhận diện file theo danh mục/nhà cung cấp.
- `excel_extractor.py`: trích xuất bảng từ Excel.
- `word_extractor.py`: trích xuất nội dung Word.
- `pdf_extractor.py`: xử lý PDF text + PDF scan.
- `gemini_extractor.py`: AI Vision (Gemini), có cache + rate-limit + model fallback.
- `post_recovery.py`: tái cấu trúc dòng OCR/raw thành record có cấu trúc.
- `normalizer.py`: chuẩn hóa schema bản ghi.
- `csv_exporter.py`: xuất CSV và báo cáo thống kê.
- `main.py`: điều phối toàn bộ bằng CLI.

**Cấu trúc output chuẩn**:
- `output/vlxd_tong_hop.csv`
- `output/theo_danh_muc/*.csv`
- `output/vlxd_raw_text.csv`
- `output/bao_cao.txt`
- `output/files_empty.txt`
- `output/extraction.log`

---

## 3) Mô tả chi tiết quá trình thực hiện

## 3.1 Thu thập dữ liệu

### Nguồn và hình thức dữ liệu
- Nguồn công bố giá VLXD từ cổng thông tin Sở Xây dựng TP.HCM (link ở mục 1).
- Dữ liệu đầu vào thực tế có nhiều định dạng:
  - PDF (text-based và scan)
  - Excel (`.xlsx`, `.xls`)
  - Word (`.doc`, `.docx`)

### Cách thu thập trong hệ thống hiện tại
- Dùng `scanner.py` quét cây thư mục dữ liệu gốc, tự động:
  - map `Mã danh mục`, `Danh mục`
  - xác định `Nhà cung cấp`
  - xác định `Loại file`
- Tất cả file được đưa vào hàng đợi xử lý theo từng loại.

---

## 3.2 Chuẩn bị dữ liệu (data preparation)

### Phương pháp chuẩn bị dữ liệu là gì?
Hệ thống áp dụng **hybrid ETL + AI-assisted extraction**:

1. **Extract theo loại nguồn**
   - Excel: đọc bảng có cấu trúc.
   - PDF text: đọc bằng parser bảng/text.
   - PDF scan: AI Vision (Gemini) + OCR fallback.
   - Word: trích xuất dạng bảng/text.

2. **Normalize schema về một cấu trúc chung**
   - Chuẩn hóa field: `Danh mục`, `Nhà cung cấp`, `Tên vật liệu`, `Đơn vị`, `Quy cách`, `Giá (chưa VAT)`, `Giá (có VAT)`, ...
   - Bổ sung metadata: `File nguồn`, `Loại file`.

3. **Làm sạch số liệu giá trong notebook**
   - Parse số từ chuỗi giá.
   - Tạo `gia_hieu_dung = gia_co_vat_num` fallback `gia_chua_vat_num`.
   - Chuẩn hóa chuỗi text (strip/gom khoảng trắng).

4. **Phân tách dữ liệu chất lượng thấp**
   - Record dạng raw OCR được tách riêng (`vlxd_raw_text.csv`) để QA.

### Kết quả chuẩn bị dữ liệu
- Từ `output/bao_cao.txt` (run mới nhất `2026-03-12 23:52:59`):  
  - `records_total = 7138`  
  - `records_structured = 7100`  
  - `records_raw_text = 38`  
  - theo loại file: `excel = 2837`, `pdf = 4298`, `word = 3`.
- Từ notebook (`vlxd_data_analyst_report.ipynb`): đã cập nhật theo snapshot mới, phân tích trên khoảng `7100` records structured.

> Lưu ý: chênh nhẹ giữa `pdf = 4298` (trong `bao_cao.txt`) và `pdf = 4263` (trong `vlxd_tong_hop.csv`) do báo cáo tổng hợp tính trên `all_records` (gồm cả raw), còn CSV tổng hợp chỉ gồm structured records.

---

## 3.3 Chọn mô hình nào? Đặc trưng gì? Vì sao?

## A. Mô hình trích xuất dữ liệu

### Mô hình/giải pháp được chọn
- **Gemini Vision** (mặc định: `gemini-2.5-flash-lite`) cho PDF scan.
- **OCR fallback** (Tesseract) khi không dùng Gemini hoặc API không khả dụng.
- **Rule-based parser** cho file structured (Excel/PDF text/Word).

### Vì sao chọn cách này?
- Dữ liệu thực tế có nhiều tài liệu scan chất lượng không đồng đều.
- Nếu chỉ OCR hoặc chỉ rule-based sẽ không đủ robust.
- Kết hợp AI Vision + parser giúp cân bằng:
  - độ bao phủ
  - chất lượng trích xuất bảng
  - chi phí/giới hạn quota.

### Đặc trưng (features) ở tầng trích xuất
- Đặc trưng nội dung: `Tên vật liệu`, `Đơn vị`, `Quy cách`, `Giá`, `Nhà sản xuất`, `Xuất xứ`, `Ghi chú`.
- Đặc trưng ngữ cảnh: `Danh mục`, `Nhà cung cấp`, `File nguồn`, `Loại file`.

## B. Mô hình phân tích dữ liệu (analytics model)

Hiện tại bài toán là **phân tích mô tả + phát hiện bất thường**, chưa phải bài toán dự báo.

- Mô hình phân tích chính:
  - Thống kê mô tả theo nhóm (`groupby`, median, min-max, tỷ lệ phủ giá).
  - Outlier detection bằng **IQR** và **Z-score** theo từng danh mục.

### Công thức sử dụng
- IQR:
  - `IQR = Q3 - Q1`
  - outlier nếu `x < Q1 - 1.5*IQR` hoặc `x > Q3 + 1.5*IQR`
- Z-score:
  - `z = (x - mean) / std`
  - outlier nếu `|z| >= 3`

---

## 3.4 Thiết kế thành phần biểu diễn dữ liệu

Notebook `vlxd_data_analyst_report.ipynb` dùng hệ biểu diễn đa lớp:

1. **Bảng tổng quan chất lượng dữ liệu**
   - tổng records, duplicate, missingness.
   - giúp đánh giá độ tin cậy trước khi đọc biểu đồ.

2. **Biểu đồ cơ cấu**
   - Bar chart số record theo danh mục.
   - Bar chart top nhà cung cấp.
   - Mục tiêu: thấy cấu trúc phân bố nguồn dữ liệu.

3. **Biểu đồ phân phối giá**
   - Boxplot theo danh mục.
   - Histogram + KDE toàn cục.
   - Mục tiêu: nhận diện skewness, độ phân tán, vùng bất thường.

4. **Biểu đồ quan hệ đa chiều**
   - Heatmap `Danh mục x Loại file`.
   - Scatter `Giá chưa VAT` vs `Giá có VAT`.
   - Mục tiêu: xem quan hệ giữa các chiều dữ liệu và consistency giá.

5. **Bảng phân tích outlier + top giá**
   - Bảng outlier summary theo danh mục.
   - Top giá cao/thấp để phục vụ kiểm tra nghiệp vụ.

6. **Pareto**
   - Xác định danh mục trọng yếu theo nguyên tắc 80/20.

---

## 3.5 Thuật toán và thiết kế xử lý

### Thuật toán điều phối tổng thể (pipeline)

1. Scan dữ liệu đầu vào.
2. Route theo loại file.
3. Extract bản ghi thô.
4. Recover raw/OCR (nếu có).
5. Normalize schema.
6. Tách structured/raw.
7. Export CSV + report.
8. EDA + outlier analysis trên notebook.

### Thiết kế chịu lỗi (resilience design)
- Retry/backoff khi gặp lỗi quota/rate-limit.
- Model fallback chain khi model chính exhausted.
- Cache kết quả theo file và timestamp để tránh gọi API lặp lại.
- Không dừng toàn pipeline khi lỗi cục bộ từng file.

---

## 4) Kết quả đã đạt được (tổng hợp nhanh)

## 4.1 Kết quả extraction (theo `output/bao_cao.txt` mới nhất)

- `files_total`: 176
- `files_success`: 166
- `files_empty`: 10
- `files_error`: 0
- `records_total`: 7138
- `records_structured`: 7100
- `records_raw_text`: 38
- `elapsed_seconds`: 866.2
- `records_by_file_type`:
  - `excel`: 2837
  - `pdf`: 4298
  - `word`: 3

## 4.2 Kết quả phân tích trong notebook (đã cập nhật theo snapshot mới)

- Data snapshot phân tích: khoảng `7100` records.
- Records có `gia_hieu_dung`: `6846`.
- Duplicate rows: `183`.
- Danh mục volume lớn: `VẬT LIỆU LỢP`, `BÓNG ĐÈN VÀ PHỤ KIỆN ĐIỆN`, `ỐNG NHỰA`.
- Cơ cấu nguồn file trong bảng tổng hợp: `pdf` chiếm tỷ trọng chính, sau đó `excel`.

---

## 5) Trả lời trực tiếp các câu hỏi trọng tâm

## 5.1 Phương pháp thu thập dữ liệu / chuẩn bị dữ liệu là gì?

- Thu thập theo hướng **batch ingestion đa định dạng** từ bộ hồ sơ công bố giá VLXD.
- Chuẩn bị dữ liệu theo hướng **hybrid ETL**:
  - rule-based extraction cho dữ liệu structured,
  - AI Vision/OCR cho dữ liệu scan,
  - chuẩn hóa schema + làm sạch trường giá + tách raw để QA.

## 5.2 Chọn lựa mô hình nào, đặc trưng gì, như thế nào?

- Mô hình trích xuất:
  - Gemini Vision (`gemini-2.5-flash-lite`) + OCR fallback.
- Mô hình phân tích:
  - thống kê mô tả + IQR/Z-score (không dùng mô hình dự báo ở giai đoạn hiện tại).
- Đặc trưng chính:
  - `Danh mục`, `Nhà cung cấp`, `Tên vật liệu`, `Đơn vị`, `Quy cách`, `Giá chưa VAT`, `Giá có VAT`, `Loại file`, `File nguồn`.

## 5.3 Thiết kế thành phần biểu diễn dữ liệu như thế nào?

- Thiết kế theo lớp:
  - chất lượng dữ liệu -> cơ cấu -> phân phối -> quan hệ -> outlier -> kết luận.
- Kết hợp bảng (định lượng chính xác) và biểu đồ (trực quan nhanh).
- Mỗi cụm biểu đồ có markdown phân tích chuyên sâu đi kèm trong notebook.

## 5.4 Thuật toán gì, thiết kế ra sao?

- Thuật toán extraction: parser theo loại file + AI OCR parsing.
- Thuật toán làm sạch: chuẩn hóa text, parse numeric giá, tạo giá hiệu dụng.
- Thuật toán phát hiện bất thường: IQR + Z-score theo từng danh mục.
- Thiết kế hệ thống: module hóa + cache + backoff + fallback + báo cáo kết quả.

---

## 6) Hạn chế hiện tại và hướng nâng cấp

### Hạn chế
- Một phần dữ liệu scan vẫn cần QA thủ công.
- Có bản ghi giá bằng `0` làm nhiễu thống kê phân phối.
- Dữ liệu giá có thể khác đơn vị đo/quy cách nên so sánh ngang còn rủi ro.

### Hướng nâng cấp đề xuất
1. Chuẩn hóa đơn vị đo trước khi so sánh giá liên danh mục.
2. Thêm cờ lineage (`structured`/`ocr_raw`/`ocr_recovered`) ở bảng tổng hợp.
3. Thiết lập rule cảnh báo dữ liệu (`gia <= 0`, giá vượt ngưỡng theo danh mục).
4. Bổ sung dashboard theo kỳ thời gian để theo dõi biến động giá.
5. Đồng bộ snapshot phân tích: sau mỗi run extraction, xuất mới `vlxd_tong_hop.csv` và re-run notebook để tránh lệch số liệu giữa `bao_cao.txt` và EDA.

---

## 7) Tài liệu tham chiếu nội bộ

- `README.md`
- `main.py`
- `gemini_extractor.py`
- `output/bao_cao.txt`
- `vlxd_data_analyst_report.ipynb`

---

## 8) Kết luận

Hệ thống hiện tại đã hình thành một chu trình tương đối hoàn chỉnh cho dữ liệu giá VLXD: từ thu thập đa nguồn, trích xuất hybrid (rule-based + AI), chuẩn hóa dữ liệu, đến phân tích chuyên sâu trong notebook. Báo cáo này là bản tổng hợp chuẩn để làm baseline cho các đợt cập nhật dữ liệu và nâng cấp mô hình/thuật toán trong tương lai.

# ArchiChatbotAI - VLXD Data Extraction Tool

Tool trich xuat du lieu gia vat lieu xay dung tu nhieu loai file (`.pdf`, `.xlsx`, `.xls`, `.doc`, `.docx`) va xuat ra CSV de tong hop/phan tich.

Du an duoc toi uu cho bo du lieu tai:
`D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end\BẢNG GIÁ`

---

## 1) Muc tieu du an

- Quet hang loat file tu thu muc goc theo danh muc VLXD.
- Tu dong nhan dien loai file va trich xuat data.
- Uu tien lay du lieu dang bang (structured records).
- Ho tro PDF scan/chat luong kem bang AI Vision free-tier.
- Xuat CSV tong hop va CSV theo tung danh muc.

---

## 2) Tien do da hoan thanh (cap nhat den hien tai)

### Hoan thanh chinh

- Da xay dung day du pipeline xu ly:
  - `scanner.py`: quet thu muc, phan loai file.
  - `excel_extractor.py`: trich xuat tu Excel.
  - `word_extractor.py`: trich xuat tu Word.
  - `pdf_extractor.py`: text PDF + scan PDF.
  - `normalizer.py`: chuan hoa truong du lieu.
  - `csv_exporter.py`: xuat CSV + bao cao.
  - `main.py`: CLI orchestration.

- Da nang cap xu ly PDF scan:
  - OCR fallback (`pytesseract` + `pypdfium2`).
  - AI Vision extractor (`gemini_extractor.py`) voi `google-genai` SDK moi.
  - Chuyen model mac dinh sang `gemini-2.5-flash-lite` (free-tier hieu qua hon).
  - Them `post_recovery.py` de parse lai cac dong `[OCR TEXT]` thanh records co cau truc.

- Da fix cac diem kho:
  - Loi `429 Too Many Requests` do quota/rate limit.
  - JSON response dai bi cat giua chung (truncated JSON).
  - Retry/backoff + fallback model chain.
  - Cache ket qua de chay lai nhanh va tiet kiem quota.

### Ket qua chay thuc te gan nhat (PDF-only)

Nguon: `output/bao_cao.txt`

- `files_total`: **84**
- `files_success`: **84**
- `files_empty`: **0**
- `files_error`: **0**
- `records_total`: **1241**
- `records_structured`: **1183**
- `records_raw_text`: **58**
- `elapsed_seconds`: **5826.1** (~97 phut)

> Luu y: Bao cao tren la lan chay `--only-pdf`.

---

## 3) Diem dac biet ky thuat

- **Hybrid extraction**:
  - PDF text-based: `pdfplumber`.
  - PDF scan: Gemini Vision free-tier.
  - OCR fallback neu can.

- **Gemini free-tier optimization**:
  - Batch nhieu trang/request (`pages_per_request`).
  - Rate limit control + exponential backoff.
  - Model fallback chain khi mot model bi exhausted.
  - Cache ket qua theo file + timestamp.

- **Resilience**:
  - Khong dung pipeline khi 1 file loi.
  - Van xuat du lieu phan da trich xuat duoc.
  - Tach `raw_text` record de tranh lam ban CSV chinh.
  - Co tang `post-recovery` de giam dong OCR bi don chuoi trong CSV.

---

## 4) Cau truc output

Mac dinh output tai `output/`:

- `vlxd_tong_hop.csv`: CSV tong hop (neu khong chia danh muc).
- `theo_danh_muc/*.csv`: CSV theo tung danh muc.
- `vlxd_raw_text.csv`: record dang text/raw can review them.
- `bao_cao.txt`: bao cao thong ke lan chay.
- `files_empty.txt`: danh sach file khong trich xuat duoc (neu co).
- `extraction.log`: log chi tiet.

---

## 5) Huong dan cai dat

### 5.1 Tao moi truong va cai thu vien

```bash
pip install -r requirements.txt
```

### 5.2 Cau hinh API key Gemini (free)

1. Tao key tai: <https://aistudio.google.com/apikey>
2. Tao file `.env` trong thu muc project:

```env
GEMINI_API_KEY=your_api_key_here
```

Co file mau: `.env.example`

---

## 6) Cach chay tool

### 6.1 Chay toan bo (khuyen nghi)

```bash
python main.py --split-by-category
```

### 6.2 Chay theo loai file

```bash
python main.py --only-pdf --split-by-category
python main.py --only-excel --split-by-category
python main.py --only-word --split-by-category
```

### 6.3 Chay nhanh/kiem soat

```bash
python main.py --no-gemini        # tat Gemini, chi OCR
python main.py --no-ocr           # tat OCR/Gemini cho PDF scan
python main.py --verbose          # log rat chi tiet (debug)
python main.py --output-dir output
```

---

## 7) Cac che do chay toi uu nhat

### Khuyen nghi cho bo du lieu lon

- Chay PDF rieng truoc:
  - `python main.py --only-pdf --split-by-category`
- Sau do chay Excel + Word.
- Khong bat `--verbose` khi chay full de giam log noise va tang toc.
- Neu bi dung do quota, chay lai sau:
  - He thong co cache, se tranh xu ly lai nhung file da xong.

### Khi gap 429 TooManyRequests

- Day thuong la van de quota/rate limit theo ngay/model.
- Tool da co:
  - Backoff tu dong.
  - Chuyen model fallback tu dong.
- Cach xu ly toi uu:
  1. Tam dung lan chay.
  2. Chay lai sau 10-30 phut, hoac ngay hom sau neu het quota ngay.
  3. Dam bao van dung `gemini-2.5-flash-lite` (mac dinh).

---

## 8) Gioi han va huong xu ly tiep

### Gioi han hien tai

- Mot so bang scan qua mo/xoay/lech co the tra ve `raw_text`.
- Gia tri so o mot vai dong van can review thu cong.

### Backlog de nang chat luong tiep

- Post-processor cho gia tri gia (regex + validation).
- Rule map theo tung nha cung cap/danh muc de giam nham cot.
- Them che do QA: doi chieu tong so dong OCR vs tong so dong trong bang.
- Them checkpoint run-level de resume tinh theo tung file/batch.

---

## 9) Tai lieu file chinh

- `main.py`: entry point CLI.
- `pdf_extractor.py`: extraction logic cho PDF.
- `gemini_extractor.py`: AI Vision extraction + quota/backoff/cache.
- `requirements.txt`: dependency list.
- `output/bao_cao.txt`: thong ke ket qua lan chay gan nhat.

---

## 10) Lenh de xac thuc nhanh sau moi thay doi

```bash
python main.py --only-pdf --split-by-category
python main.py --only-excel --split-by-category
python main.py --only-word --split-by-category
```

Kiem tra nhanh:

- `output/bao_cao.txt`
- `output/theo_danh_muc/*.csv`
- `output/vlxd_raw_text.csv`

---

## Trang thai tong quan

- **Pipeline da hoan thien va dang dung on dinh tren bo du lieu thuc te.**
- **PDF scan da duoc nang cap manh nho Gemini Vision free-tier.**
- **Da co co che toi uu de chay batch lon va xu ly rate-limit.**

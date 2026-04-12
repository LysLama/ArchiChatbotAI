"""
Module: Gemini Vision Extractor (FREE tier)
============================================
Sử dụng Google Gemini API (free tier) để trích xuất bảng giá từ PDF scan.

SDK: google-genai (mới, thay thế google-generativeai đã deprecated)

Giới hạn free tier (2026):
  - gemini-2.0-flash-lite: ~15 RPM, ~1000 RPD
  - Cần tối ưu: gộp trang, cache, rate limit thông minh

Yêu cầu:
  - pip install google-genai
  - API key miễn phí: https://aistudio.google.com/apikey
  - Set GEMINI_API_KEY trong .env hoặc biến môi trường
"""

import os
import re
import json
import time
import hashlib
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import date

logger = logging.getLogger(__name__)

# ============================================================
# Gemini client setup (new SDK: google-genai)
# ============================================================

_GEMINI_AVAILABLE = False
_client = None


def _load_env():
    """Load API key từ .env file nếu có."""
    env_file = Path(__file__).parent / '.env'
    if env_file.exists():
        for line in env_file.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, _, value = line.partition('=')
                os.environ.setdefault(key.strip(), value.strip())


def init_gemini() -> bool:
    """Khởi tạo Gemini client. Trả về True nếu thành công."""
    global _GEMINI_AVAILABLE, _client

    if _GEMINI_AVAILABLE and _client is not None:
        return True

    _load_env()

    api_key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not api_key:
        logger.warning(
            "Không tìm thấy GEMINI_API_KEY. "
            "Tạo key miễn phí tại: https://aistudio.google.com/apikey"
        )
        return False

    try:
        from google import genai
        _client = genai.Client(api_key=api_key)
        _GEMINI_AVAILABLE = True
        logger.info("Gemini API khởi tạo thành công (free tier, SDK mới)")
        return True
    except Exception as e:
        logger.error(f"Lỗi khởi tạo Gemini: {e}")
        return False


# ============================================================
# Cache - Lưu kết quả để không mất quota khi chạy lại
# ============================================================

CACHE_DIR = Path(__file__).parent / '.gemini_cache'


def _cache_key(filepath: Path, page_nums: list) -> str:
    """Tạo cache key từ file path + page numbers."""
    content = f"{filepath.resolve()}:{page_nums}:{filepath.stat().st_mtime}"
    return hashlib.md5(content.encode()).hexdigest()


def _get_cached(filepath: Path, page_nums: list) -> Optional[list]:
    """Lấy kết quả từ cache nếu có."""
    if not CACHE_DIR.exists():
        return None

    key = _cache_key(filepath, page_nums)
    cache_file = CACHE_DIR / f"{key}.json"

    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding='utf-8'))
            logger.debug(f"  Cache hit: {filepath.name}")
            return data
        except Exception:
            pass
    return None


def _save_cache(filepath: Path, page_nums: list, records: list):
    """Lưu kết quả vào cache."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = _cache_key(filepath, page_nums)
    cache_file = CACHE_DIR / f"{key}.json"

    try:
        cache_file.write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8'
        )
    except Exception as e:
        logger.debug(f"  Lỗi lưu cache: {e}")


# ============================================================
# PDF to Images
# ============================================================


def pdf_pages_to_pil_images(
    filepath: Path, page_nums: list = None, scale: float = 2.0
) -> list:
    """Convert các trang PDF thành PIL Images."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        logger.error("Cần cài pypdfium2")
        return []

    try:
        pdf = pdfium.PdfDocument(filepath)
        n_pages = len(pdf)

        if page_nums is None:
            page_nums = list(range(n_pages))
        else:
            page_nums = [p for p in page_nums if 0 <= p < n_pages]

        results = []
        for pn in page_nums:
            page = pdf[pn]
            bitmap = page.render(scale=scale)
            pil_img = bitmap.to_pil()
            results.append((pn, pil_img))

        pdf.close()
        return results
    except Exception as e:
        logger.error(f"  Lỗi render PDF: {filepath.name} - {e}")
        return []


# ============================================================
# Gemini Vision API
# ============================================================

# Prompt cho trích xuất bảng giá VLXD
EXTRACTION_PROMPT = """Bạn là chuyên gia trích xuất dữ liệu từ bảng giá vật liệu xây dựng (VLXD) Việt Nam.

Hãy xem các hình ảnh đính kèm (các trang từ file bảng giá PDF scan) và trích xuất TẤT CẢ dữ liệu bảng thành JSON.

**QUY TẮC:**
1. Trích xuất MỌI hàng dữ liệu trong bảng (không bỏ sót)
2. Nếu bảng bị xoay ngang, hãy đọc theo hướng đúng
3. Giữ nguyên số liệu giá (không làm tròn, không thay đổi)
4. Nếu ô bị mờ/không đọc được, ghi "???"
5. Trả về ĐÚNG format JSON bên dưới

**OUTPUT FORMAT (JSON array):**
```json
[
  {
    "stt": "1",
    "ten_vat_lieu": "Tên vật liệu đầy đủ",
    "don_vi": "m3/tấn/cái/...",
    "quy_cach": "Quy cách/kích thước nếu có",
    "gia_chua_vat": "Giá chưa VAT (số)",
    "gia_co_vat": "Giá có VAT (số)",
    "nha_san_xuat": "Nhà sản xuất nếu có",
    "xuat_xu": "Xuất xứ nếu có",
    "ghi_chu": "Ghi chú nếu có"
  }
]
```

**LƯU Ý:**
- Chỉ trả về JSON array, KHÔNG có text giải thích
- Bỏ các trường không có dữ liệu
- Giá trị giá: chỉ ghi số (VD: "15500", "1250000")
- Nếu trang không có bảng giá (chỉ là công văn/thư), trả về []
"""

OCR_TEXT_RECOVERY_PROMPT = """Bạn nhận được OCR text rất nhiễu từ bảng giá VLXD scan.
Nhiệm vụ: tái cấu trúc thành JSON records sạch, chỉ lấy các dòng có dữ liệu vật liệu/đơn vị/giá.

YÊU CẦU:
1) Bỏ toàn bộ đoạn công văn hành chính (Kính gửi, Nơi nhận, cam kết...)
2) Ưu tiên giữ các dòng có dấu hiệu bảng giá: STT, tên vật liệu, đơn vị, quy cách, giá
3) Giá trị giá chỉ giữ số (ví dụ: 1250000), bỏ ký hiệu tiền
4) Nếu không chắc chắn trường nào thì bỏ trường đó, KHÔNG bịa
5) Chỉ trả JSON array, không giải thích

Format:
[
  {
    "stt": "1",
    "ten_vat_lieu": "...",
    "don_vi": "...",
    "quy_cach": "...",
    "gia_chua_vat": "1230000",
    "gia_co_vat": "1328400",
    "ghi_chu": "..."
  }
]
"""

# ============================================================
# Rate limiting & Quota tracking (quan trọng cho free tier)
# ============================================================

_last_request_time = 0.0
_consecutive_429_count = 0

# Khoảng cách TỐI THIỂU giữa 2 request (giây)
# Free tier ~15 RPM → 1 req mỗi 4s, nhưng để an toàn dùng 12s
MIN_REQUEST_INTERVAL = 12.0

# Quota hàng ngày (per model)
_daily_requests = {}  # model_name -> count
_daily_date = None
MAX_DAILY_REQUESTS_PER_MODEL = 45  # Safe limit per model

# Model fallback chain - mỗi model có quota RIÊNG
# Khi 1 model hết quota → tự động chuyển sang model tiếp theo
MODEL_FALLBACK_CHAIN = [
    "gemini-2.5-flash-lite",   # Nhanh nhất, quota cao nhất
    "gemini-2.0-flash-lite",   # Backup
    "gemini-2.5-flash",        # Mạnh hơn nhưng quota thấp hơn
    "gemini-2.0-flash",        # Backup cuối
]

# Track models đã bị exhausted hôm nay
_exhausted_models = set()  # set of model names


def _rate_limit_wait():
    """Đợi đủ thời gian giữa các request."""
    global _last_request_time, _consecutive_429_count

    now = time.time()
    elapsed = now - _last_request_time

    # Nếu đã bị 429 nhiều lần, tăng thời gian chờ
    effective_interval = MIN_REQUEST_INTERVAL
    if _consecutive_429_count > 0:
        # Exponential backoff: 30s, 60s, 120s, ...
        effective_interval = min(30 * (2 ** (_consecutive_429_count - 1)), 300)
        logger.info(
            f"  [Rate limit recovery] Đợi {effective_interval:.0f}s "
            f"(sau {_consecutive_429_count} lần bị 429)"
        )

    if elapsed < effective_interval:
        wait = effective_interval - elapsed
        if wait > 2:
            logger.debug(f"  Đợi {wait:.0f}s trước request tiếp...")
        time.sleep(wait)

    _last_request_time = time.time()


def _check_and_increment_quota(model_name: str) -> bool:
    """Kiểm tra và tăng quota counter cho model cụ thể."""
    global _daily_requests, _daily_date

    today = date.today()
    if _daily_date != today:
        _daily_requests = {}
        _daily_date = today
        _exhausted_models.clear()

    count = _daily_requests.get(model_name, 0)
    if count >= MAX_DAILY_REQUESTS_PER_MODEL:
        return False

    _daily_requests[model_name] = count + 1
    total = sum(_daily_requests.values())
    logger.debug(f"  Quota {model_name}: {count+1}/{MAX_DAILY_REQUESTS_PER_MODEL} (total: {total})")
    return True


def _get_available_model(preferred: str = None) -> Optional[str]:
    """Lấy model còn quota. Tự động fallback nếu model preferred bị exhausted."""
    chain = MODEL_FALLBACK_CHAIN.copy()

    # Đưa preferred lên đầu
    if preferred and preferred in chain:
        chain.remove(preferred)
        chain.insert(0, preferred)
    elif preferred:
        chain.insert(0, preferred)

    for model in chain:
        if model not in _exhausted_models:
            return model

    logger.error("  TẤT CẢ models đều hết quota hôm nay!")
    return None


def _mark_model_exhausted(model_name: str):
    """Đánh dấu model đã hết quota."""
    _exhausted_models.add(model_name)
    remaining = [m for m in MODEL_FALLBACK_CHAIN if m not in _exhausted_models]
    if remaining:
        logger.warning(f"  Model {model_name} hết quota → chuyển sang {remaining[0]}")
    else:
        logger.error(f"  Model {model_name} hết quota. Không còn model nào khả dụng!")


# Sentinel: phân biệt "rate limit failure" vs "thực sự không có data"
class RateLimitExhausted(Exception):
    """Raised khi đã retry hết mà vẫn bị 429."""
    pass


def extract_tables_with_gemini(
    images: list,
    model_name: str = None,
    max_retries: int = 3,
) -> List[Dict[str, Any]]:
    """
    Gửi hình ảnh tới Gemini để trích xuất bảng giá.
    Tự động fallback sang model khác khi bị 429.

    Raises:
        RateLimitExhausted: Khi TẤT CẢ models đều hết quota
    """
    global _consecutive_429_count

    if not _GEMINI_AVAILABLE or _client is None:
        return []

    if not images:
        return []

    # Tự động chọn model còn quota
    active_model = _get_available_model(model_name)
    if not active_model:
        raise RateLimitExhausted("Tất cả models hết quota")

    if not _check_and_increment_quota(active_model):
        _mark_model_exhausted(active_model)
        # Thử model tiếp theo
        active_model = _get_available_model()
        if not active_model:
            raise RateLimitExhausted("Tất cả models hết quota")
        _check_and_increment_quota(active_model)

    # Build content parts: prompt + images
    content_parts = [EXTRACTION_PROMPT]
    for img in images:
        content_parts.append(img)

    for attempt in range(max_retries + 1):
        try:
            _rate_limit_wait()

            logger.debug(f"  Gemini request: {len(images)} ảnh, model={active_model}")

            response = _client.models.generate_content(
                model=active_model,
                contents=content_parts,
                config={
                    "temperature": 0.1,
                    "max_output_tokens": 65536,
                },
            )

            # Thành công → reset 429 counter
            _consecutive_429_count = 0

            if not response or not response.text:
                logger.warning(f"  Gemini ({active_model}) trả về response rỗng")
                return []

            records = _parse_gemini_response(response.text)
            return records

        except RateLimitExhausted:
            raise

        except Exception as e:
            error_msg = str(e).lower()

            if '429' in error_msg or 'quota' in error_msg or 'resource_exhausted' in error_msg:
                _consecutive_429_count += 1

                # Thử chuyển sang model khác NGAY (không cần đợi lâu)
                _mark_model_exhausted(active_model)
                next_model = _get_available_model()

                if next_model and next_model != active_model:
                    logger.info(f"  → Chuyển sang {next_model}")
                    active_model = next_model
                    _check_and_increment_quota(active_model)
                    time.sleep(5)  # Chờ ngắn rồi thử model mới
                    continue
                elif attempt < max_retries:
                    # Không còn model khác, exponential backoff
                    wait = min(30 * (2 ** attempt), 300)
                    logger.warning(
                        f"  429! Đợi {wait}s (retry {attempt+1}/{max_retries})..."
                    )
                    time.sleep(wait)
                else:
                    raise RateLimitExhausted(
                        f"Tất cả models hết quota sau {max_retries+1} lần retry"
                    )

            elif 'safety' in error_msg or 'block' in error_msg:
                logger.warning(f"  Safety filter, bỏ qua batch")
                return []

            else:
                logger.error(f"  Gemini error ({active_model}, attempt {attempt+1}): {e}")
                if attempt < max_retries:
                    time.sleep(5)
                else:
                    return []

    return []


def _parse_gemini_response(text: str) -> List[Dict[str, Any]]:
    """
    Parse JSON response từ Gemini.
    Xử lý các case: markdown code block, truncated JSON, mixed text.
    """
    text = text.strip()

    # Loại bỏ markdown code block
    if text.startswith('```'):
        lines = text.split('\n')
        start = 1 if lines[0].strip().startswith('```') else 0
        end = len(lines)
        for i in range(len(lines) - 1, -1, -1):
            if lines[i].strip() == '```':
                end = i
                break
        text = '\n'.join(lines[start:end]).strip()

    # Thử parse trực tiếp
    try:
        data = json.loads(text)
        if isinstance(data, list):
            logger.debug(f"  JSON parsed OK: {len(data)} items")
            return data
        elif isinstance(data, dict):
            for key in ('data', 'records', 'items', 'rows'):
                if key in data and isinstance(data[key], list):
                    return data[key]
            return [data]
        return []
    except json.JSONDecodeError:
        pass

    # Tìm JSON array trong text (nếu có text thừa trước/sau)
    match = re.search(r'\[[\s\S]*\]', text)
    if match:
        try:
            data = json.loads(match.group())
            if isinstance(data, list):
                logger.debug(f"  JSON extracted from text: {len(data)} items")
                return data
        except json.JSONDecodeError:
            pass

    # Xử lý JSON bị TRUNCATED (response bị cắt giữa chừng)
    # Tìm vị trí bắt đầu array
    arr_start = text.find('[')
    if arr_start >= 0:
        json_text = text[arr_start:]

        # Thử cắt tại "}" cuối cùng rồi đóng array
        last_brace = json_text.rfind('}')
        if last_brace > 0:
            truncated = json_text[:last_brace + 1] + ']'
            try:
                data = json.loads(truncated)
                if isinstance(data, list) and len(data) > 0:
                    logger.info(f"  JSON truncated recovery: {len(data)} items (từ ~{len(text)} chars)")
                    return data
            except json.JSONDecodeError:
                pass

        # Nếu vẫn fail, thử parse từng object riêng lẻ
        records = []
        for m in re.finditer(r'\{[^{}]*\}', json_text):
            try:
                obj = json.loads(m.group())
                if 'ten_vat_lieu' in obj or 'stt' in obj:
                    records.append(obj)
            except json.JSONDecodeError:
                continue

        if records:
            logger.info(f"  JSON individual parse: {len(records)} items")
            return records

    logger.warning(f"  Không parse được JSON ({len(text)} chars)")
    logger.debug(f"  Response preview: {text[:300]}")
    return []


# ============================================================
# Main extraction function
# ============================================================


def extract_pdf_with_gemini(
    filepath: Path,
    model_name: str = "gemini-2.5-flash-lite",
    pages_per_request: int = 5,
    scale: float = 2.0,
) -> List[Dict[str, Any]]:
    """
    Trích xuất dữ liệu từ PDF scan bằng Gemini Vision API.

    Trả về list records, hoặc [] nếu không có data/lỗi.
    Khi bị rate limit, sẽ cache partial results và tiếp tục lần sau.
    """
    if not init_gemini():
        return []

    # Check cache
    all_page_nums = []  # key: tất cả trang
    cached = _get_cached(filepath, all_page_nums)
    if cached is not None:
        logger.info(f"  [CACHE] {filepath.name}: {len(cached)} records")
        return cached

    # Render PDF → images
    page_images = pdf_pages_to_pil_images(filepath, page_nums=None, scale=scale)

    if not page_images:
        logger.warning(f"  Không render được PDF: {filepath.name}")
        return []

    n_pages = len(page_images)
    logger.info(f"  [GEMINI] {filepath.name}: {n_pages} trang, {(n_pages + pages_per_request - 1) // pages_per_request} batches")

    all_records = []
    rate_limit_hit = False

    # Gộp trang thành batches
    for batch_start in range(0, n_pages, pages_per_request):
        batch = page_images[batch_start:batch_start + pages_per_request]
        batch_images = [img for _, img in batch]
        batch_pages = [pn for pn, _ in batch]

        logger.info(f"    Batch trang {[p+1 for p in batch_pages]}...")

        try:
            records = extract_tables_with_gemini(
                images=batch_images,
                model_name=model_name,
            )

            # Thêm metadata
            for rec in records:
                rec['_source'] = 'gemini'
                rec['_pages'] = [p + 1 for p in batch_pages]

            all_records.extend(records)

            if records:
                logger.info(f"    → {len(records)} records")
            else:
                logger.info(f"    → Trang này không có bảng giá (OK)")

        except RateLimitExhausted as e:
            logger.warning(
                f"    ⚠ Rate limit! Đã trích xuất {len(all_records)} records, "
                f"còn {n_pages - batch_start - len(batch)}/{n_pages} trang chưa xử lý. "
                f"Chạy lại để tiếp tục (có cache)."
            )
            rate_limit_hit = True
            break

    # Lưu cache (kể cả partial results)
    if all_records:
        _save_cache(filepath, all_page_nums, all_records)
        logger.info(
            f"  {'[PARTIAL]' if rate_limit_hit else '[OK]'} "
            f"{filepath.name}: {len(all_records)} records"
        )

    return all_records


def extract_records_from_ocr_text(
    ocr_text: str,
    model_name: str = "gemini-2.5-flash-lite",
    max_chars: int = 40000,
) -> List[Dict[str, Any]]:
    """
    Parse lại raw OCR text thành records có cấu trúc.
    Dùng cho các case fallback OCR bị dồn vào 1 dòng [OCR TEXT].
    """
    if not ocr_text or len(ocr_text.strip()) < 80:
        return []

    if not init_gemini():
        return []

    active_model = _get_available_model(model_name)
    if not active_model:
        return []

    if not _check_and_increment_quota(active_model):
        _mark_model_exhausted(active_model)
        active_model = _get_available_model()
        if not active_model:
            return []
        _check_and_increment_quota(active_model)

    payload_text = ocr_text[:max_chars]
    content = (
        OCR_TEXT_RECOVERY_PROMPT
        + "\n\n--- OCR TEXT START ---\n"
        + payload_text
        + "\n--- OCR TEXT END ---"
    )

    try:
        _rate_limit_wait()
        response = _client.models.generate_content(
            model=active_model,
            contents=content,
            config={
                "temperature": 0.1,
                "max_output_tokens": 32768,
            },
        )
        if not response or not response.text:
            return []

        records = _parse_gemini_response(response.text)
        for rec in records:
            rec["_source"] = "raw_text_recovery"
        return records
    except Exception as e:
        logger.debug(f"  OCR text recovery error: {e}")
        return []


# ============================================================
# Test
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s [%(levelname)s] %(message)s'
    )

    print("=" * 60)
    print("  GEMINI VISION EXTRACTOR TEST (SDK mới)")
    print("=" * 60)

    if not init_gemini():
        print("\n[!] Cần set GEMINI_API_KEY")
        print("    1. Tạo key miễn phí: https://aistudio.google.com/apikey")
        print("    2. Tạo file .env:")
        print("       GEMINI_API_KEY=your_key_here")
        exit(1)

    test_file = Path(
        r"D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end"
        r"\BẢNG GIÁ\20. ỐNG NHỰA\NHUA BAO MINH - THANG 12\VB - BANG GIA.pdf"
    )

    if test_file.exists():
        print(f"\nTest file: {test_file.name}")
        records = extract_pdf_with_gemini(test_file, pages_per_request=5)

        print(f"\nKết quả: {len(records)} records")
        for i, rec in enumerate(records[:5]):
            print(f"\n  [{i+1}]")
            for k, v in rec.items():
                if not k.startswith('_'):
                    print(f"    {k}: {v}")
    else:
        print(f"File không tồn tại: {test_file}")

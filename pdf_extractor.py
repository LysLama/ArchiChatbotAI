"""
Module 4: PDF Extractor - Trích xuất dữ liệu từ file PDF
Chức năng:
  - Dùng pdfplumber trích xuất bảng từ PDF text-based
  - Gemini Vision API (free tier) cho PDF scan/image-based  
  - OCR fallback (Tesseract + pypdfium2) nếu không có Gemini
  - Tự động phát hiện PDF text vs scan
  - Tiền xử lý ảnh (xoay, tăng contrast) cải thiện OCR
"""

import re
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

import pdfplumber

logger = logging.getLogger(__name__)

# Keywords giúp nhận diện cột
HEADER_KEYWORDS = {'stt', 'tên vật liệu', 'nhóm vật liệu', 'đơn vị', 'giá', 'quy cách'}

# Kiểm tra Gemini Vision availability
_GEMINI_AVAILABLE = False
try:
    from gemini_extractor import init_gemini, extract_pdf_with_gemini, RateLimitExhausted
    _GEMINI_AVAILABLE = True
except ImportError:
    pass

# Kiểm tra OCR dependencies (fallback)
_OCR_AVAILABLE = False
try:
    import pytesseract
    import pypdfium2 as pdfium
    from PIL import Image, ImageEnhance, ImageFilter
    _OCR_AVAILABLE = True
except ImportError:
    pass


# ============================================================
# Phần 1: Các hàm phụ trợ chung
# ============================================================

def normalize_cell(val: Any) -> str:
    """Chuẩn hóa giá trị ô."""
    if val is None:
        return ''
    text = str(val).strip()
    text = re.sub(r'\s+', ' ', text)
    return text


def is_price_table_header(row: list) -> bool:
    """Kiểm tra xem row có phải là header của bảng giá."""
    if not row:
        return False
    row_text = ' '.join(normalize_cell(v).lower() for v in row if v)
    matches = sum(1 for kw in HEADER_KEYWORDS if kw in row_text)
    return matches >= 2


def map_columns_from_header(header: list) -> Dict[int, str]:
    """Map column index -> standard name từ header row."""
    col_map = {}
    
    for idx, cell in enumerate(header):
        val = normalize_cell(cell).lower()
        if not val:
            continue
        
        if 'stt' in val or val == 'tt':
            col_map[idx] = 'stt'
        elif 'nhóm vật liệu' in val:
            col_map[idx] = 'nhom_vat_lieu'
        elif 'tên vật liệu' in val:
            col_map[idx] = 'ten_vat_lieu'
        elif 'đơn vị' in val:
            col_map[idx] = 'don_vi'
        elif 'tiêu chuẩn' in val or 'quy chuẩn' in val:
            col_map[idx] = 'tieu_chuan_ky_thuat'
        elif 'quy cách' in val:
            col_map[idx] = 'quy_cach'
        elif 'nhà sản xuất' in val:
            col_map[idx] = 'nha_san_xuat'
        elif 'xuất xứ' in val:
            col_map[idx] = 'xuat_xu'
        elif 'điều kiện' in val:
            col_map[idx] = 'dieu_kien_thuong_mai'
        elif 'vận chuyển' in val:
            col_map[idx] = 'van_chuyen'
        elif 'ghi chú' in val:
            col_map[idx] = 'ghi_chu'
        elif 'giá' in val and ('chưa' in val or 'bán' in val):
            if 'gia_chua_vat' not in col_map.values():
                col_map[idx] = 'gia_chua_vat'
        elif 'giá' in val and 'vat' in val:
            col_map[idx] = 'gia_co_vat'
    
    return col_map


def is_scan_pdf(filepath: Path) -> bool:
    """
    Kiểm tra xem PDF có phải dạng scan/image không.
    """
    try:
        pdf = pdfplumber.open(filepath)
        if not pdf.pages:
            pdf.close()
            return False
        
        page = pdf.pages[0]
        text = (page.extract_text() or '').strip()
        images = page.images or []
        pdf.close()
        
        # Nếu không có text nhưng có images -> scan PDF
        if len(text) < 50 and len(images) > 0:
            return True
        return False
    except Exception:
        return False


# ============================================================
# Phần 2: Trích xuất từ PDF text-based (dùng pdfplumber)
# ============================================================

def extract_tables_from_pdf(filepath: Path) -> List[Dict[str, Any]]:
    """Trích xuất bảng dữ liệu từ PDF text-based dùng pdfplumber."""
    records = []
    
    try:
        pdf = pdfplumber.open(filepath)
    except Exception as e:
        logger.error(f"Không mở được PDF: {filepath.name} - {e}")
        return records
    
    all_tables = []
    
    for page_num, page in enumerate(pdf.pages, 1):
        try:
            tables = page.extract_tables()
            if tables:
                for table in tables:
                    all_tables.append((page_num, table))
        except Exception as e:
            logger.warning(f"  Lỗi extract bảng trang {page_num}: {e}")
    
    pdf.close()
    
    if not all_tables:
        return records
    
    for page_num, table in all_tables:
        if not table or len(table) < 2:
            continue
        
        header_idx = None
        for idx, row in enumerate(table):
            if is_price_table_header(row):
                header_idx = idx
                break
        
        if header_idx is None:
            if len(table) > 1:
                header_idx = 0
                col_map = map_columns_from_header(table[0])
                if len(col_map) < 2:
                    continue
            else:
                continue
        
        col_map = map_columns_from_header(table[header_idx])
        if len(col_map) < 2:
            continue
        
        for row_idx in range(header_idx + 1, len(table)):
            row = table[row_idx]
            
            if not row or not any(normalize_cell(v) for v in row):
                continue
            
            first_val = normalize_cell(row[0]).lower() if row else ''
            if first_val.startswith('[') or first_val.startswith('vật liệu'):
                continue
            if any(kw in first_val for kw in ['ghi chú', 'phân tích', 'nơi nhận', 'lưu:']):
                continue
            
            record = {'_page': page_num, '_row': row_idx + 1}
            has_data = False
            
            for col_idx, std_name in col_map.items():
                if col_idx < len(row):
                    val = normalize_cell(row[col_idx])
                    record[std_name] = val
                    if val and std_name not in ('stt',):
                        has_data = True
                else:
                    record[std_name] = ''
            
            if has_data and record.get('ten_vat_lieu', ''):
                records.append(record)
    
    return records


# ============================================================
# Phần 3: OCR cho PDF scan/image-based (dùng pypdfium2 + Tesseract)
# ============================================================

def preprocess_image_for_ocr(img):
    """
    Tiền xử lý ảnh để cải thiện chất lượng OCR.
    - Grayscale
    - Tăng contrast
    - Sharpen
    - Tự động xoay nếu ảnh nằm ngang
    """
    if not _OCR_AVAILABLE:
        return img
    
    # Tự động xoay nếu ảnh nằm ngang (width > height)
    w, h = img.size
    if w > h * 1.2:
        img = img.rotate(90, expand=True)
    
    # Convert sang grayscale
    img = img.convert('L')
    
    # Tăng contrast
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(1.8)
    
    # Sharpen
    img = img.filter(ImageFilter.SHARPEN)
    
    return img


def ocr_single_page(filepath: Path, page_num: int, scale: float = 2.5) -> str:
    """OCR 1 trang PDF dùng pypdfium2 + Tesseract."""
    if not _OCR_AVAILABLE:
        return ''
    
    try:
        pdf = pdfium.PdfDocument(filepath)
        if page_num >= len(pdf):
            pdf.close()
            return ''
        
        page = pdf[page_num]
        bitmap = page.render(scale=scale)
        img = bitmap.to_pil()
        pdf.close()
        
        # Tiền xử lý
        img = preprocess_image_for_ocr(img)
        
        # OCR với tiếng Việt + Anh
        text = pytesseract.image_to_string(
            img,
            lang='vie+eng',
            config='--psm 3 --oem 3'
        )
        
        return text.strip()
    except Exception as e:
        logger.debug(f"  OCR lỗi trang {page_num + 1}: {e}")
        return ''


def is_readable_ocr_text(text: str) -> bool:
    """
    Kiểm tra text OCR có đọc được không.
    Text lộn xộn (bảng xoay, grid lines) thường có tỉ lệ ký tự đặc biệt cao.
    """
    if not text or len(text) < 50:
        return False
    
    # Đếm ký tự tiếng Việt / chữ cái thông thường
    alpha_chars = sum(1 for c in text if c.isalpha())
    total_chars = len(text)
    
    # Nếu < 30% là chữ cái → text lộn xộn
    alpha_ratio = alpha_chars / total_chars if total_chars > 0 else 0
    
    # Đếm từ có ý nghĩa (>= 2 ký tự)
    words = re.findall(r'[a-zA-ZÀ-ỹ]{2,}', text)
    
    return alpha_ratio > 0.3 and len(words) > 10


def ocr_pdf_to_text(filepath: Path) -> str:
    """
    OCR toàn bộ PDF scan, trả về text gộp từ các trang đọc được.
    """
    if not _OCR_AVAILABLE:
        logger.warning("OCR không khả dụng (thiếu pytesseract/pypdfium2)")
        return ''
    
    try:
        pdf = pdfium.PdfDocument(filepath)
        n_pages = len(pdf)
        pdf.close()
    except Exception as e:
        logger.error(f"  Không mở được PDF: {filepath.name} - {e}")
        return ''
    
    logger.debug(f"  OCR: {filepath.name} ({n_pages} trang)")
    
    all_text_parts = []
    readable_pages = 0
    
    for page_idx in range(n_pages):
        text = ocr_single_page(filepath, page_idx, scale=2.5)
        
        if not text:
            continue
        
        if is_readable_ocr_text(text):
            all_text_parts.append(f"[Trang {page_idx + 1}]\n{text}")
            readable_pages += 1
        else:
            # Thử lại với scale cao hơn cho trang khó đọc
            text_retry = ocr_single_page(filepath, page_idx, scale=3.5)
            if text_retry and is_readable_ocr_text(text_retry):
                all_text_parts.append(f"[Trang {page_idx + 1}]\n{text_retry}")
                readable_pages += 1
            else:
                all_text_parts.append(
                    f"[Trang {page_idx + 1} - KHÔNG ĐỌC ĐƯỢC: "
                    f"bảng scan dày đặc hoặc ảnh xoay]"
                )
    
    logger.debug(f"  OCR hoàn tất: {readable_pages}/{n_pages} trang đọc được")
    
    return '\n\n'.join(all_text_parts)


def extract_ocr_pdf(filepath: Path) -> List[Dict[str, Any]]:
    """
    Trích xuất dữ liệu từ PDF scan bằng OCR.
    Trả về raw OCR text (vì bảng scan quá phức tạp để parse tự động).
    """
    ocr_text = ocr_pdf_to_text(filepath)
    
    if not ocr_text:
        return []
    
    return [{
        'ten_vat_lieu': f'[OCR TEXT] {filepath.name}',
        'ghi_chu': ocr_text[:4000] if len(ocr_text) > 4000 else ocr_text,
        '_type': 'raw_text',
        '_source': 'ocr',
    }]


# ============================================================
# Phần 4: Entry point
# ============================================================

def extract_text_from_pdf(filepath: Path) -> str:
    """Trích xuất toàn bộ text từ PDF text-based (fallback)."""
    try:
        pdf = pdfplumber.open(filepath)
        text_parts = []
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
        pdf.close()
        return '\n'.join(text_parts)
    except Exception as e:
        logger.error(f"Không đọc được text từ PDF: {filepath.name} - {e}")
        return ''


def extract_pdf(filepath: Path, enable_ocr: bool = True, use_gemini: bool = True) -> List[Dict[str, Any]]:
    """
    Entry point: trích xuất dữ liệu từ file PDF.
    
    Quy trình:
    1. Thử trích xuất bảng trực tiếp (text-based PDF)
    2. Nếu là scan PDF → Gemini Vision (free tier) - ưu tiên
    3. Fallback: OCR (Tesseract) nếu không có Gemini
    4. Fallback cuối: trích xuất raw text
    """
    # Bước 1: Thử trích xuất bảng trực tiếp
    records = extract_tables_from_pdf(filepath)
    if records:
        return records
    
    # Bước 2: Kiểm tra scan PDF
    scan = is_scan_pdf(filepath)
    
    if scan and enable_ocr:
        # Ưu tiên Gemini Vision (free tier) - chất lượng tốt nhất
        if use_gemini and _GEMINI_AVAILABLE:
            try:
                if init_gemini():
                    logger.info(f"  PDF scan → Gemini Vision: {filepath.name}")
                    records = extract_pdf_with_gemini(filepath)
                    if records:
                        return records
                    else:
                        logger.info(f"  Gemini: không tìm thấy bảng giá trong file")
            except RateLimitExhausted:
                logger.warning(f"  Gemini rate limited, chuyển sang OCR fallback: {filepath.name}")
            except Exception as e:
                logger.warning(f"  Gemini lỗi ({type(e).__name__}), chuyển sang OCR: {e}")
        
        # Fallback: Tesseract OCR
        if _OCR_AVAILABLE:
            logger.info(f"  PDF scan → OCR fallback: {filepath.name}")
            records = extract_ocr_pdf(filepath)
            if records:
                return records
        
        if not _GEMINI_AVAILABLE and not _OCR_AVAILABLE:
            logger.warning(f"  PDF scan nhưng không có Gemini/OCR: {filepath.name}")
    
    # Bước 3: Fallback - text thô (text-based PDF không có bảng)
    text = extract_text_from_pdf(filepath)
    if text:
        return [{
            'ten_vat_lieu': f'[RAW TEXT] {filepath.name}',
            'ghi_chu': text[:2000] if len(text) > 2000 else text,
            '_type': 'raw_text',
        }]
    
    # Scan PDF + không có công cụ nào
    if scan:
        return [{
            'ten_vat_lieu': f'[SCAN - CẦN GEMINI/OCR] {filepath.name}',
            'ghi_chu': 'File PDF dạng scan. Set GEMINI_API_KEY (free) hoặc cài Tesseract.',
            '_type': 'raw_text',
        }]
    
    return []


# ============================================================
# Test
# ============================================================
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
    
    print(f"OCR available: {_OCR_AVAILABLE}")
    
    # Test 1 file nhỏ
    test_file = Path(r"D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end\BẢNG GIÁ\18. SƠN, BỘT BẢ CÁC LOẠI\750 - Cty Sivico - đến tháng 01.2026\CV+BG.pdf")
    
    if test_file.exists():
        print(f"\nFILE: {test_file.name}")
        print(f"Scan: {is_scan_pdf(test_file)}")
        records = extract_pdf(test_file, enable_ocr=True)
        print(f"Records: {len(records)}")
        for rec in records[:2]:
            for k, v in rec.items():
                if v and not k.startswith('_'):
                    print(f"  {k}: {str(v)[:200]}")

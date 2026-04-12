"""
Module 3: Excel Extractor - Trích xuất dữ liệu từ file Excel (.xlsx/.xls)
Chức năng:
  - Đọc file .xlsx (openpyxl) và .xls (xlrd)
  - Phát hiện tự động header row và format bảng giá
  - Hỗ trợ 2 format chính: Mẫu 01 Phụ lục VIII và Mẫu VII.2
  - Trích xuất dữ liệu bảng giá từ tất cả sheet
  - Xử lý merged cells
"""

import re
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any

import openpyxl
import xlrd

logger = logging.getLogger(__name__)


# ============================================================
# Định nghĩa các cột cần trích xuất (chuẩn hóa)
# ============================================================
STANDARD_COLUMNS = [
    'stt',
    'nhom_vat_lieu',
    'ten_vat_lieu',
    'don_vi',
    'tieu_chuan_ky_thuat',
    'quy_cach',
    'nha_san_xuat',
    'xuat_xu',
    'dieu_kien_thuong_mai',
    'van_chuyen',
    'ghi_chu',
    'gia_chua_vat',       # Giá chưa bao gồm VAT
    'gia_co_vat',         # Giá đã bao gồm VAT (nếu có)
]

# ============================================================
# Mapping tên cột từ file gốc -> tên chuẩn
# ============================================================
COLUMN_MAPPING = {
    # STT
    'stt': 'stt',
    '[1]': 'stt',
    'mã hiệu': 'stt',
    
    # Nhóm vật liệu
    'nhóm vật liệu': 'nhom_vat_lieu',
    'nhóm vật liệu*': 'nhom_vat_lieu',
    
    # Tên vật liệu
    'tên vật liệu, loại vật liệu': 'ten_vat_lieu',
    'tên vật liệu, loại vật liệu*': 'ten_vat_lieu',
    'tên vật liệu/loại vật liệu xây dựng (*)': 'ten_vat_lieu',
    'tên vật liệu/loại vật liệu xây dựng': 'ten_vat_lieu',
    
    # Đơn vị
    'đơn vị tính': 'don_vi',
    'đơn vị tính (*)': 'don_vi',
    'đơn vị*': 'don_vi',
    'đơn vị': 'don_vi',
    
    # Tiêu chuẩn kỹ thuật
    'quy chuẩn, tiêu chuẩn kỹ thuật': 'tieu_chuan_ky_thuat',
    'quy chuẩn,tiêu chuẩn kỹ thuật': 'tieu_chuan_ky_thuat',
    'quy chuẩn,tiêu chuẩn kỹ thuật*': 'tieu_chuan_ky_thuat',
    'tiêu chuẩn kỹ thuật': 'tieu_chuan_ky_thuat',
    
    # Quy cách
    'quy cách': 'quy_cach',
    
    # Nhà sản xuất
    'nhà sản xuất': 'nha_san_xuat',
    
    # Xuất xứ
    'xuất xứ': 'xuat_xu',
    
    # Điều kiện thương mại
    'điều kiện thương mại': 'dieu_kien_thuong_mai',
    
    # Vận chuyển
    'vận chuyển': 'van_chuyen',
    'vận chuyển*': 'van_chuyen',
    
    # Ghi chú
    'ghi chú': 'ghi_chu',
    
    # Giá
    'giá bán (chưa bao gồm thuế giá trị gia tăng)': 'gia_chua_vat',
    'giá bán (chưa bao gồm thuế giá trị gia tăng)*': 'gia_chua_vat',
    'giá (chưa có vat) (*)': 'gia_chua_vat',
    'giá (chưa có vat)': 'gia_chua_vat',
    'giá (đã có vat)': 'gia_co_vat',
}

# Keywords để detect header row
HEADER_KEYWORDS = {'stt', 'nhóm vật liệu', 'tên vật liệu', 'đơn vị', 'mã hiệu'}

# Keywords để skip sheet (không chứa bảng giá)
SKIP_SHEET_KEYWORDS = {'nhóm vật liệu', 'tỉnh', 'huyện', 'khu vực', 'thông số', 'ví dụ',
                        'thông tin chung'}


HEADER_ARTIFACT_TOKENS_RAW = set(COLUMN_MAPPING.keys())
HEADER_ARTIFACT_TOKENS_RAW.update({
    'stt',
    'nhóm vật liệu',
    'tên vật liệu, loại vật liệu',
    'đơn vị',
    'quy chuẩn,tiêu chuẩn kỹ thuật',
    'quy cách',
    'nhà sản xuất',
    'xuất xứ',
    'điều kiện thương mại',
    'vận chuyển',
    'ghi chú',
})


def normalize_header(text: str) -> str:
    """Chuẩn hóa tên cột header."""
    if text is None:
        return ''
    text = str(text).strip().lower()
    # Loại bỏ ký tự xuống dòng
    text = re.sub(r'\s+', ' ', text)
    return text


HEADER_ARTIFACT_TOKENS = {
    normalize_header(token) for token in HEADER_ARTIFACT_TOKENS_RAW
}


def find_header_row_xlsx(ws) -> Optional[int]:
    """
    Tìm dòng header trong sheet xlsx.
    Trả về row number (1-based) hoặc None nếu không tìm thấy.
    """
    max_check = min(20, ws.max_row or 20)
    for row_idx in range(1, max_check + 1):
        row_values = []
        for col_idx in range(1, min(20, (ws.max_column or 20) + 1)):
            cell = ws.cell(row=row_idx, column=col_idx)
            val = normalize_header(cell.value)
            if val:
                row_values.append(val)
        
        # Kiểm tra xem dòng này có chứa keyword header không
        row_text = ' '.join(row_values)
        matches = sum(1 for kw in HEADER_KEYWORDS if kw in row_text)
        if matches >= 2:  # Ít nhất 2 keyword match
            return row_idx
    
    return None


def build_column_map_xlsx(ws, header_row: int) -> Dict[int, str]:
    """
    Xây dựng mapping: column index -> standard column name.
    Dựa trên header row đã tìm được.
    """
    col_map = {}
    price_col_found = False
    
    for col_idx in range(1, (ws.max_column or 20) + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        header = normalize_header(cell.value)
        
        if not header:
            continue
        
        # Tìm trong mapping
        for pattern, std_name in COLUMN_MAPPING.items():
            if pattern in header or header in pattern:
                if std_name == 'gia_chua_vat' and price_col_found:
                    continue  # Chỉ lấy cột giá đầu tiên
                col_map[col_idx] = std_name
                if std_name == 'gia_chua_vat':
                    price_col_found = True
                break
    
    # Nếu không tìm thấy cột giá qua header, check dòng ngay dưới header
    # (một số file có header phức tạp 2 dòng)
    if not price_col_found:
        next_row = header_row + 1
        for col_idx in range(1, (ws.max_column or 20) + 1):
            if col_idx in col_map:
                continue
            cell = ws.cell(row=next_row, column=col_idx)
            val = normalize_header(cell.value)
            if val and ('khu vực' in val or 'tp' in val or 'hcm' in val or 'hồ chí minh' in val):
                col_map[col_idx] = 'gia_chua_vat'
                price_col_found = True
                break
    
    return col_map


def is_data_row(row_values: list) -> bool:
    """Kiểm tra xem dòng có phải là dòng dữ liệu không."""
    if not row_values:
        return False
    
    # Dòng dữ liệu thường bắt đầu bằng STT (số) hoặc có ít nhất 3 cột có dữ liệu
    stt = str(row_values[0]).strip() if row_values[0] is not None else ''
    
    # STT là số
    if stt and re.match(r'^\d+$', stt):
        return True
    
    # Ít nhất 3 cột có dữ liệu có ý nghĩa
    non_empty = sum(1 for v in row_values if v is not None and str(v).strip())
    return non_empty >= 3


def is_note_row(row_values: list) -> bool:
    """Kiểm tra xem dòng có phải ghi chú / footer không."""
    if not row_values:
        return True
    
    first_val = str(row_values[0]).strip().lower() if row_values[0] else ''
    
    # Check footer keywords
    footer_keywords = ['ghi chú', 'phần ghi chú', 'phân tích', 'nơi nhận', 
                       'lưu:', '- trường hợp', '- đơn vị', 'mức giá kê khai',
                       'thủ trưởng', 'công ty']
    for kw in footer_keywords:
        if kw in first_val:
            return True
    
    # Check if first value starts with text pattern that indicates notes
    if first_val.startswith('-') or first_val.startswith('*'):
        return True
    
    return False


def is_artifact_record(record: Dict[str, Any]) -> bool:
    """Loại bỏ dòng header/sub-header bị parse nhầm thành dữ liệu."""
    values = [str(record.get(col, '')).strip() for col in STANDARD_COLUMNS]
    non_empty = [v for v in values if v]
    if not non_empty:
        return True

    bracket_count = sum(1 for v in non_empty if re.match(r'^\[\d+\]$', v))
    header_like_count = sum(1 for v in non_empty if normalize_header(v) in HEADER_ARTIFACT_TOKENS)

    ten_vat_lieu = str(record.get('ten_vat_lieu', '')).strip()
    stt_val = str(record.get('stt', '')).strip().lower()

    if re.match(r'^\[\d+\]$', ten_vat_lieu):
        return True
    if normalize_header(ten_vat_lieu) in HEADER_ARTIFACT_TOKENS:
        return True
    if bracket_count >= 2:
        return True
    if stt_val in {'stt', '[1]'} and header_like_count >= 2:
        return True

    return False


def extract_from_xlsx(filepath: Path) -> List[Dict[str, Any]]:
    """
    Trích xuất dữ liệu từ file .xlsx.
    Trả về danh sách dict, mỗi dict là một dòng dữ liệu.
    """
    records = []
    
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
    except Exception as e:
        logger.error(f"Không mở được file xlsx: {filepath.name} - {e}")
        return records
    
    for sheet_name in wb.sheetnames:
        # Skip các sheet không chứa bảng giá
        sheet_lower = sheet_name.strip().lower()
        if any(kw in sheet_lower for kw in SKIP_SHEET_KEYWORDS):
            logger.debug(f"  Skip sheet '{sheet_name}' (không phải bảng giá)")
            continue
        
        ws = wb[sheet_name]
        if not ws.max_row or ws.max_row < 3:
            continue
        
        # Tìm header row
        header_row = find_header_row_xlsx(ws)
        if header_row is None:
            logger.debug(f"  Không tìm thấy header trong sheet '{sheet_name}'")
            continue
        
        # Build column mapping
        col_map = build_column_map_xlsx(ws, header_row)
        if not col_map:
            logger.debug(f"  Không mapping được cột nào trong sheet '{sheet_name}'")
            continue
        
        logger.debug(f"  Sheet '{sheet_name}': header ở row {header_row}, {len(col_map)} cột mapped")
        
        # Tìm dòng bắt đầu dữ liệu (bỏ qua sub-header rows như [1], [2], ...)
        data_start = header_row + 1
        # Kiểm tra 2-3 dòng tiếp theo xem có phải sub-header không
        for check_row in range(header_row + 1, min(header_row + 4, (ws.max_row or header_row + 4) + 1)):
            first_cell = ws.cell(row=check_row, column=1).value
            first_str = str(first_cell).strip() if first_cell else ''
            if first_str.startswith('[') or not first_str:
                data_start = check_row + 1
            else:
                break
        
        # Đọc dữ liệu
        for row_idx in range(data_start, (ws.max_row or data_start) + 1):
            row_values = []
            for col_idx in range(1, (ws.max_column or 20) + 1):
                row_values.append(ws.cell(row=row_idx, column=col_idx).value)
            
            # Skip nếu là ghi chú / footer
            if is_note_row(row_values):
                continue
            
            # Skip dòng trống
            if not any(v is not None and str(v).strip() for v in row_values):
                continue
            
            # Trích xuất dữ liệu theo column map
            record = {'_sheet': sheet_name, '_row': row_idx}
            has_meaningful_data = False
            
            for col_idx, std_name in col_map.items():
                if col_idx <= len(row_values):
                    val = row_values[col_idx - 1]  # row_values is 0-based
                else:
                    val = None
                
                if val is not None:
                    val = str(val).strip()
                    if val:
                        has_meaningful_data = True
                    # Clean up newlines in values
                    val = re.sub(r'\n+', ' ', val)
                
                record[std_name] = val if val else ''
            
            if has_meaningful_data and record.get('ten_vat_lieu', '') and not is_artifact_record(record):
                records.append(record)
    
    wb.close()
    return records


def find_header_row_xls(ws) -> Optional[int]:
    """Tìm header row trong sheet xls."""
    max_check = min(20, ws.nrows)
    for row_idx in range(max_check):
        row_values = []
        for col_idx in range(min(15, ws.ncols)):
            val = ws.cell_value(row_idx, col_idx)
            if val:
                row_values.append(normalize_header(str(val)))
        
        row_text = ' '.join(row_values)
        matches = sum(1 for kw in HEADER_KEYWORDS if kw in row_text)
        if matches >= 2:
            return row_idx
    
    return None


def build_column_map_xls(ws, header_row: int) -> Dict[int, str]:
    """Build column mapping cho file xls."""
    col_map = {}
    price_col_found = False
    
    for col_idx in range(ws.ncols):
        header = normalize_header(str(ws.cell_value(header_row, col_idx)))
        
        if not header:
            continue
        
        for pattern, std_name in COLUMN_MAPPING.items():
            if pattern in header or header in pattern:
                if std_name == 'gia_chua_vat' and price_col_found:
                    continue
                col_map[col_idx] = std_name
                if std_name == 'gia_chua_vat':
                    price_col_found = True
                break
    
    if not price_col_found:
        next_row = header_row + 1
        if next_row < ws.nrows:
            for col_idx in range(ws.ncols):
                if col_idx in col_map:
                    continue
                val = normalize_header(str(ws.cell_value(next_row, col_idx)))
                if val and ('khu vực' in val or 'tp' in val or 'hcm' in val):
                    col_map[col_idx] = 'gia_chua_vat'
                    break
    
    return col_map


def extract_from_xls(filepath: Path) -> List[Dict[str, Any]]:
    """Trích xuất dữ liệu từ file .xls."""
    records = []
    
    try:
        wb = xlrd.open_workbook(filepath)
    except Exception as e:
        logger.error(f"Không mở được file xls: {filepath.name} - {e}")
        return records
    
    for sheet_name in wb.sheet_names():
        sheet_lower = sheet_name.strip().lower()
        if any(kw in sheet_lower for kw in SKIP_SHEET_KEYWORDS):
            continue
        
        ws = wb.sheet_by_name(sheet_name)
        if ws.nrows < 3:
            continue
        
        header_row = find_header_row_xls(ws)
        if header_row is None:
            continue
        
        col_map = build_column_map_xls(ws, header_row)
        if not col_map:
            continue
        
        # Tìm dòng bắt đầu dữ liệu
        data_start = header_row + 1
        for check_row in range(header_row + 1, min(header_row + 4, ws.nrows)):
            first_val = str(ws.cell_value(check_row, 0)).strip()
            if first_val.startswith('[') or not first_val:
                data_start = check_row + 1
            else:
                break
        
        for row_idx in range(data_start, ws.nrows):
            row_values = [ws.cell_value(row_idx, c) for c in range(ws.ncols)]
            
            if is_note_row(row_values):
                continue
            
            if not any(str(v).strip() for v in row_values if v):
                continue
            
            record = {'_sheet': sheet_name, '_row': row_idx + 1}
            has_meaningful_data = False
            
            for col_idx, std_name in col_map.items():
                val = row_values[col_idx] if col_idx < len(row_values) else None
                if val is not None:
                    val = str(val).strip()
                    if val:
                        has_meaningful_data = True
                    val = re.sub(r'\n+', ' ', val)
                record[std_name] = val if val else ''
            
            if has_meaningful_data and record.get('ten_vat_lieu', '') and not is_artifact_record(record):
                records.append(record)
    
    return records


def extract_excel(filepath: Path) -> List[Dict[str, Any]]:
    """
    Entry point: trích xuất dữ liệu từ file Excel (xlsx hoặc xls).
    """
    ext = filepath.suffix.lower()
    
    if ext == '.xlsx':
        return extract_from_xlsx(filepath)
    elif ext == '.xls':
        return extract_from_xls(filepath)
    else:
        logger.error(f"Không hỗ trợ extension: {ext}")
        return []


# ============================================================
# Test trực tiếp
# ============================================================
if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.DEBUG)
    
    test_files = [
        Path(r"D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end\BẢNG GIÁ\1.THÉP\THEP NHA BE - giữ nguyên giá\Công Bố Giá HCM 2025.xlsx"),
        Path(r"D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end\BẢNG GIÁ\18. SƠN, BỘT BẢ CÁC LOẠI\750 - Cty Sivico - đến tháng 01.2026\Bảng giá niêm yết.xlsx"),
    ]
    
    for fp in test_files:
        if not fp.exists():
            print(f"[SKIP] {fp.name}")
            continue
        
        print(f"\n{'='*60}")
        print(f"FILE: {fp.name}")
        print(f"{'='*60}")
        
        records = extract_excel(fp)
        print(f"  Trích xuất được {len(records)} dòng dữ liệu")
        
        for i, rec in enumerate(records[:3]):
            print(f"\n  --- Record {i+1} ---")
            for k, v in rec.items():
                if v and not k.startswith('_'):
                    print(f"    {k}: {v[:80] if isinstance(v, str) else v}")

"""
Module 6: Data Normalizer - Chuẩn hóa dữ liệu
Chức năng:
  - Chuẩn hóa giá trị giá (xóa dấu phẩy, chấm thừa, convert số)
  - Chuẩn hóa đơn vị
  - Thêm metadata: danh mục, nhà cung cấp, file nguồn
  - Loại bỏ dữ liệu trùng lặp
"""

import re
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


def clean_price(value: str) -> str:
    """
    Chuẩn hóa giá trị giá.
    Ví dụ: '16,400' -> '16400', '1.166.666,67' -> '1166666.67'
    """
    if not value:
        return ''
    
    value = str(value).strip()

    # Loại bỏ ký tự không phải số, dấu chấm, dấu phẩy, dấu trừ
    value = re.sub(r'[^\d.,\-]', '', value)
    
    if not value or value == '-':
        return ''
    
    # Xử lý giá theo nhiều kiểu phân tách (VN + quốc tế)
    if '.' in value and ',' in value:
        # Chọn dấu thập phân theo ký tự xuất hiện sau cùng.
        if value.rfind(',') > value.rfind('.'):
            # VN: 1.166.666,67 -> 1166666.67
            value = value.replace('.', '').replace(',', '.')
        else:
            # US: 1,166,666.67 -> 1166666.67
            value = value.replace(',', '')
    elif '.' in value:
        parts = value.split('.')
        # Dạng ngăn nghìn: 75.000 hoặc 1.166.666
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            value = ''.join(parts)
    elif ',' in value:
        parts = value.split(',')
        # Dạng ngăn nghìn: 75,000 hoặc 1,166,666
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            value = ''.join(parts)
        else:
            # Dạng thập phân dùng dấu phẩy: 12,5 -> 12.5
            value = value.replace(',', '.')
    
    try:
        num = float(value)
        if num == int(num):
            return str(int(num))
        return str(round(num, 2))
    except ValueError:
        return value


def clean_percentage(value: str) -> str:
    """Chuẩn hóa giá trị phần trăm."""
    if not value:
        return ''
    value = str(value).strip()
    value = value.replace('%', '').strip()
    
    try:
        num = float(value)
        # Nếu là tỉ lệ nhỏ (0.0x), convert sang phần trăm
        if -1 < num < 1 and num != 0:
            return f"{round(num * 100, 2)}%"
        return f"{round(num, 2)}%"
    except ValueError:
        return value


def clean_text(value: str) -> str:
    """Chuẩn hóa text: loại bỏ khoảng trắng thừa, newline."""
    if not value:
        return ''
    text = str(value).strip()
    text = re.sub(r'\s+', ' ', text)
    # Loại bỏ dấu " thay cho ditto marks
    if text == '"' or text == '〃':
        return ''
    return text


def clean_unit(value: str) -> str:
    """Chuẩn hóa đơn vị tính."""
    if not value:
        return ''
    
    unit = str(value).strip().lower()
    
    # Mapping đơn vị phổ biến
    unit_map = {
        'đ/kg': 'đồng/kg',
        'đ/m': 'đồng/m',
        'đ/m2': 'đồng/m2',
        'đ/m3': 'đồng/m3',
        'đ/tấn': 'đồng/tấn',
        'mét': 'mét',
        'm': 'mét',
        'kg': 'kg',
        'tấn': 'tấn',
        'm2': 'm2',
        'm3': 'm3',
        'bộ': 'bộ',
        'cái': 'cái',
        'cuộn': 'cuộn',
        'hộp': 'hộp',
        'lon': 'lon',
        'thùng': 'thùng',
    }
    
    return unit_map.get(unit, value.strip())


def normalize_record(record: Dict[str, Any], 
                     category_code: str = '',
                     category_name: str = '',
                     vendor: str = '',
                     source_file: str = '',
                     file_type: str = '') -> Dict[str, str]:
    """
    Chuẩn hóa 1 record dữ liệu.
    Thêm metadata và clean tất cả các trường.
    """
    normalized = {
        # Metadata
        'danh_muc_ma': category_code,
        'danh_muc': category_name,
        'nha_cung_cap': vendor,
        'file_nguon': source_file,
        'loai_file': file_type,
        
        # Data fields
        'stt': clean_text(record.get('stt', '')),
        'nhom_vat_lieu': clean_text(record.get('nhom_vat_lieu', '')),
        'ten_vat_lieu': clean_text(record.get('ten_vat_lieu', '')),
        'don_vi': clean_unit(record.get('don_vi', '')),
        'tieu_chuan_ky_thuat': clean_text(record.get('tieu_chuan_ky_thuat', '')),
        'quy_cach': clean_text(record.get('quy_cach', '')),
        'nha_san_xuat': clean_text(record.get('nha_san_xuat', '')),
        'xuat_xu': clean_text(record.get('xuat_xu', '')),
        'dieu_kien_thuong_mai': clean_text(record.get('dieu_kien_thuong_mai', '')),
        'van_chuyen': clean_text(record.get('van_chuyen', '')),
        'ghi_chu': clean_text(record.get('ghi_chu', '')),
        'gia_chua_vat': clean_price(record.get('gia_chua_vat', '')),
        'gia_co_vat': clean_price(record.get('gia_co_vat', '')),
    }
    
    return normalized


def normalize_records(records: List[Dict[str, Any]],
                      category_code: str = '',
                      category_name: str = '',
                      vendor: str = '',
                      source_file: str = '',
                      file_type: str = '') -> List[Dict[str, str]]:
    """
    Chuẩn hóa danh sách records.
    Loại bỏ raw_text records (chỉ giữ structured data).
    """
    normalized = []
    
    for record in records:
        # Skip raw text records nhưng vẫn giữ để log
        if record.get('_type') == 'raw_text':
            normalized.append(normalize_record(
                record, category_code, category_name, 
                vendor, source_file, file_type
            ))
            continue
        
        norm = normalize_record(
            record, category_code, category_name,
            vendor, source_file, file_type
        )
        
        # Chỉ giữ records có tên vật liệu
        if norm['ten_vat_lieu']:
            normalized.append(norm)
    
    return normalized


# ============================================================
# Test
# ============================================================
if __name__ == "__main__":
    # Test clean_price
    test_prices = [
        '16400', '16,400', '1.166.666,67', '1166666.6666666665',
        '0%', '-300', '', None, '27897'
    ]
    
    for p in test_prices:
        print(f"  clean_price('{p}') -> '{clean_price(str(p) if p else '')}'")

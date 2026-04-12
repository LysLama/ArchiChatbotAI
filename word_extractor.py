"""
Module 5: Word Extractor - Trích xuất dữ liệu từ file DOC/DOCX
Chức năng:
  - .docx: dùng python-docx đọc bảng trong document
  - .doc: chuyển đổi sang text (hỗ trợ hạn chế)
"""

import re
import logging
import subprocess
from pathlib import Path
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

# Reuse header detection logic
HEADER_KEYWORDS = {'stt', 'tên vật liệu', 'nhóm vật liệu', 'đơn vị', 'giá', 'quy cách'}


def normalize_cell(val: Any) -> str:
    """Chuẩn hóa giá trị ô."""
    if val is None:
        return ''
    text = str(val).strip()
    text = re.sub(r'\s+', ' ', text)
    return text


def is_header_row(row_texts: list) -> bool:
    """Kiểm tra row có phải header không."""
    row_combined = ' '.join(v.lower() for v in row_texts if v)
    matches = sum(1 for kw in HEADER_KEYWORDS if kw in row_combined)
    return matches >= 2


def map_columns(header_cells: list) -> Dict[int, str]:
    """Map column index -> standard name."""
    col_map = {}
    for idx, val in enumerate(header_cells):
        val_lower = val.lower().strip()
        if not val_lower:
            continue
        
        if 'stt' in val_lower or val_lower == 'tt':
            col_map[idx] = 'stt'
        elif 'nhóm vật liệu' in val_lower:
            col_map[idx] = 'nhom_vat_lieu'
        elif 'tên vật liệu' in val_lower:
            col_map[idx] = 'ten_vat_lieu'
        elif 'đơn vị' in val_lower:
            col_map[idx] = 'don_vi'
        elif 'tiêu chuẩn' in val_lower or 'quy chuẩn' in val_lower:
            col_map[idx] = 'tieu_chuan_ky_thuat'
        elif 'quy cách' in val_lower:
            col_map[idx] = 'quy_cach'
        elif 'nhà sản xuất' in val_lower:
            col_map[idx] = 'nha_san_xuat'
        elif 'xuất xứ' in val_lower:
            col_map[idx] = 'xuat_xu'
        elif 'điều kiện' in val_lower:
            col_map[idx] = 'dieu_kien_thuong_mai'
        elif 'vận chuyển' in val_lower:
            col_map[idx] = 'van_chuyen'
        elif 'ghi chú' in val_lower:
            col_map[idx] = 'ghi_chu'
        elif 'giá' in val_lower and ('chưa' in val_lower or 'bán' in val_lower):
            if 'gia_chua_vat' not in col_map.values():
                col_map[idx] = 'gia_chua_vat'
    
    return col_map


def extract_from_docx(filepath: Path) -> List[Dict[str, Any]]:
    """Trích xuất bảng từ file .docx."""
    records = []
    
    try:
        from docx import Document
        doc = Document(filepath)
    except Exception as e:
        logger.error(f"Không mở được file docx: {filepath.name} - {e}")
        return records
    
    # Trích xuất từ các bảng trong document
    for table_idx, table in enumerate(doc.tables):
        if len(table.rows) < 2:
            continue
        
        # Tìm header row
        header_idx = None
        for row_idx, row in enumerate(table.rows):
            cells = [normalize_cell(cell.text) for cell in row.cells]
            if is_header_row(cells):
                header_idx = row_idx
                break
        
        if header_idx is None:
            continue
        
        # Map columns
        header_cells = [normalize_cell(cell.text) for cell in table.rows[header_idx].cells]
        col_map = map_columns(header_cells)
        
        if len(col_map) < 2:
            continue
        
        # Extract data rows
        for row_idx in range(header_idx + 1, len(table.rows)):
            row = table.rows[row_idx]
            cells = [normalize_cell(cell.text) for cell in row.cells]
            
            if not any(cells):
                continue
            
            # Skip sub-header or notes
            first_val = cells[0].lower() if cells else ''
            if first_val.startswith('[') or 'ghi chú' in first_val:
                continue
            
            record = {'_table': table_idx + 1, '_row': row_idx + 1}
            has_data = False
            
            for col_idx, std_name in col_map.items():
                if col_idx < len(cells):
                    val = cells[col_idx]
                    record[std_name] = val
                    if val and std_name not in ('stt',):
                        has_data = True
                else:
                    record[std_name] = ''
            
            if has_data and record.get('ten_vat_lieu', ''):
                records.append(record)
    
    # Nếu không có bảng, trích xuất text từ paragraphs
    if not records:
        text_parts = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                text_parts.append(text)
        
        if text_parts:
            full_text = '\n'.join(text_parts)
            records.append({
                'ten_vat_lieu': f'[RAW TEXT] {filepath.name}',
                'ghi_chu': full_text[:2000],
                '_type': 'raw_text',
            })
    
    return records


def extract_from_doc(filepath: Path) -> List[Dict[str, Any]]:
    """
    Trích xuất từ file .doc (định dạng cũ).
    Thử convert sang text bằng nhiều phương pháp.
    """
    records = []
    text = ''
    
    # Phương pháp 1: Thử dùng python-docx (đôi khi cũng đọc được .doc)
    try:
        from docx import Document
        doc = Document(filepath)
        for para in doc.paragraphs:
            if para.text.strip():
                text += para.text.strip() + '\n'
        
        # Cũng thử extract tables
        for table in doc.tables:
            for row in table.rows:
                cells = [normalize_cell(cell.text) for cell in row.cells]
                if any(cells):
                    text += ' | '.join(cells) + '\n'
    except Exception:
        pass
    
    # Phương pháp 2: Thử antiword (nếu có cài)
    if not text:
        try:
            result = subprocess.run(
                ['antiword', str(filepath)],
                capture_output=True, text=True, timeout=30,
                encoding='utf-8', errors='replace'
            )
            if result.returncode == 0:
                text = result.stdout
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
    
    if text:
        records.append({
            'ten_vat_lieu': f'[RAW TEXT] {filepath.name}',
            'ghi_chu': text[:2000],
            '_type': 'raw_text',
        })
    else:
        logger.warning(f"Không đọc được file .doc: {filepath.name}")
    
    return records


def extract_word(filepath: Path) -> List[Dict[str, Any]]:
    """
    Entry point: trích xuất dữ liệu từ file Word.
    """
    ext = filepath.suffix.lower()
    
    if ext == '.docx':
        return extract_from_docx(filepath)
    elif ext == '.doc':
        return extract_from_doc(filepath)
    else:
        logger.error(f"Không hỗ trợ extension: {ext}")
        return []


# ============================================================
# Test
# ============================================================
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    
    test_files = [
        Path(r"D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end\BẢNG GIÁ\13. NHỰA ĐƯỜNG NHŨ TƯƠNG\961.Cty TNNH cung ứng nhựa đường ADCo- tháng 8-12.2025\Công văn đề nghị công bố giá - TP. HCM.docx"),
    ]
    
    for fp in test_files:
        if not fp.exists():
            print(f"[SKIP] {fp.name}")
            continue
        
        print(f"FILE: {fp.name}")
        records = extract_word(fp)
        print(f"Records: {len(records)}")
        for rec in records[:3]:
            for k, v in rec.items():
                if v and not k.startswith('_'):
                    print(f"  {k}: {str(v)[:100]}")

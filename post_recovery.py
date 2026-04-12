"""
Module: Post Recovery cho dữ liệu raw OCR
=========================================
Mục tiêu:
  - Bắt các record dạng [OCR TEXT]/[RAW TEXT] sau extract PDF
  - Dùng Gemini text recovery để parse lại thành records có cấu trúc
  - Giảm số dòng rác bị dồn vào cột 'ghi_chu'
"""

import logging
from pathlib import Path
from typing import List, Dict, Any

from gemini_extractor import extract_records_from_ocr_text

logger = logging.getLogger(__name__)


RAW_MARKERS = ("[OCR TEXT]", "[RAW TEXT]", "[SCAN -")


def _is_raw_record(record: Dict[str, Any]) -> bool:
    ten = str(record.get("ten_vat_lieu", "") or "")
    rec_type = str(record.get("_type", "") or "")
    return rec_type == "raw_text" or any(ten.startswith(m) for m in RAW_MARKERS)


def _sanitize_recovered_record(rec: Dict[str, Any], source_name: str) -> Dict[str, Any]:
    """
    Chuẩn hóa record recover để khớp schema pipeline hiện tại.
    """
    out = {
        "stt": rec.get("stt", ""),
        "ten_vat_lieu": rec.get("ten_vat_lieu", ""),
        "don_vi": rec.get("don_vi", ""),
        "quy_cach": rec.get("quy_cach", ""),
        "gia_chua_vat": rec.get("gia_chua_vat", ""),
        "gia_co_vat": rec.get("gia_co_vat", ""),
        "nha_san_xuat": rec.get("nha_san_xuat", ""),
        "xuat_xu": rec.get("xuat_xu", ""),
        "ghi_chu": rec.get("ghi_chu", ""),
        "_source": "raw_text_recovery",
    }

    # Bỏ record quá rỗng để tránh thêm rác
    has_name = bool(str(out["ten_vat_lieu"]).strip())
    has_price = bool(str(out["gia_chua_vat"]).strip() or str(out["gia_co_vat"]).strip())
    if not has_name and not has_price:
        return {}

    # Nếu tên quá ngắn và chỉ có ký tự rác thì bỏ
    if has_name and len(str(out["ten_vat_lieu"]).strip()) < 3:
        return {}

    return out


def recover_raw_records(raw_records: List[Dict[str, Any]], source_path: Path) -> List[Dict[str, Any]]:
    """
    Recover các raw record sau extract PDF.

    Strategy:
    - Giữ nguyên records structured đã tốt
    - Với mỗi raw record, thử parse lại từ ghi_chu bằng Gemini text recovery
    - Nếu recover được thì thay raw record bằng recovered records
    - Nếu recover thất bại thì giữ nguyên raw record
    """
    if not raw_records:
        return raw_records

    recovered_all: List[Dict[str, Any]] = []
    raw_count = 0
    recovered_count = 0

    for rec in raw_records:
        if not _is_raw_record(rec):
            recovered_all.append(rec)
            continue

        raw_count += 1
        ocr_text = str(rec.get("ghi_chu", "") or "")

        if len(ocr_text) < 120:
            recovered_all.append(rec)
            continue

        logger.info(f"  [RECOVERY] Thử parse lại raw OCR: {source_path.name}")
        parsed = extract_records_from_ocr_text(ocr_text)

        if not parsed:
            recovered_all.append(rec)
            continue

        sanitized_batch = []
        for p in parsed:
            clean = _sanitize_recovered_record(p, source_path.name)
            if clean:
                sanitized_batch.append(clean)

        if sanitized_batch:
            recovered_all.extend(sanitized_batch)
            recovered_count += len(sanitized_batch)
            logger.info(
                f"  [RECOVERY OK] {source_path.name}: +{len(sanitized_batch)} records"
            )
        else:
            recovered_all.append(rec)

    if raw_count:
        logger.info(
            f"  [RECOVERY SUMMARY] {source_path.name}: "
            f"raw_in={raw_count}, recovered_out={recovered_count}"
        )

    return recovered_all


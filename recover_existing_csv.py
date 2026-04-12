"""
Hau xu ly toan bo CSV da xuat.

Muc tieu:
- Tim cac dong [OCR TEXT]/[RAW TEXT] trong CSV da co
- Recover lai thanh records co cau truc bang Gemini text recovery
- Ghi de lai file CSV tai cho (co backup .bak)
"""

import csv
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List

import gemini_extractor as gx
from gemini_extractor import init_gemini, extract_records_from_ocr_text


RAW_PREFIXES = ("[OCR TEXT]", "[RAW TEXT]", "[SCAN -")

FIELD_MAP = {
    "stt": "STT",
    "nhom_vat_lieu": "Nhóm vật liệu",
    "ten_vat_lieu": "Tên vật liệu",
    "don_vi": "Đơn vị",
    "tieu_chuan_ky_thuat": "Tiêu chuẩn kỹ thuật",
    "quy_cach": "Quy cách",
    "nha_san_xuat": "Nhà sản xuất",
    "xuat_xu": "Xuất xứ",
    "dieu_kien_thuong_mai": "Điều kiện thương mại",
    "van_chuyen": "Vận chuyển",
    "gia_chua_vat": "Giá (chưa VAT)",
    "gia_co_vat": "Giá (có VAT)",
    "ghi_chu": "Ghi chú",
}


def is_raw_row(row: Dict[str, str]) -> bool:
    ten = (row.get("Tên vật liệu") or "").strip()
    return any(ten.startswith(p) for p in RAW_PREFIXES)


def row_to_template(row: Dict[str, str], headers: List[str]) -> Dict[str, str]:
    return {h: row.get(h, "") for h in headers}


def recovered_to_row(
    recovered: Dict[str, str],
    base_row: Dict[str, str],
    headers: List[str],
) -> Dict[str, str]:
    out = row_to_template(base_row, headers)
    # clear data columns (giu metadata)
    for vn_field in FIELD_MAP.values():
        if vn_field in out:
            out[vn_field] = ""

    for src_key, vn_col in FIELD_MAP.items():
        if vn_col in out:
            val = recovered.get(src_key, "")
            out[vn_col] = "" if val is None else str(val)

    return out


def process_csv(path: Path, min_note_len: int = 120) -> Dict[str, int]:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        rows = list(reader)

    if not headers or not rows:
        return {"raw_rows": 0, "recovered_rows": 0, "kept_raw": 0, "written_rows": len(rows)}

    new_rows: List[Dict[str, str]] = []
    raw_rows = 0
    recovered_rows = 0
    kept_raw = 0

    for row in rows:
        if not is_raw_row(row):
            new_rows.append(row)
            continue

        raw_rows += 1
        note = (row.get("Ghi chú") or "").strip()
        if len(note) < min_note_len:
            new_rows.append(row)
            kept_raw += 1
            continue

        recs = extract_records_from_ocr_text(note)
        if not recs:
            new_rows.append(row)
            kept_raw += 1
            continue

        good_batch = 0
        for rec in recs:
            name = str(rec.get("ten_vat_lieu", "") or "").strip()
            if len(name) < 3:
                continue
            new_rows.append(recovered_to_row(rec, row, headers))
            good_batch += 1

        if good_batch == 0:
            new_rows.append(row)
            kept_raw += 1
        else:
            recovered_rows += good_batch

    # backup
    backup_path = path.with_suffix(path.suffix + ".bak")
    if not backup_path.exists():
        backup_path.write_bytes(path.read_bytes())

    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(new_rows)

    return {
        "raw_rows": raw_rows,
        "recovered_rows": recovered_rows,
        "kept_raw": kept_raw,
        "written_rows": len(new_rows),
    }


def main():
    parser = argparse.ArgumentParser(description="Recover raw OCR rows from existing CSV files")
    parser.add_argument("--output-dir", default=r"D:\Procj\Doan\Extract_data\output")
    parser.add_argument("--only-category-dir", action="store_true", help="Only process output/theo_danh_muc")
    parser.add_argument("--only-file", default="", help="Only process one CSV filename (exact match)")
    parser.add_argument("--min-note-len", type=int, default=120)
    args = parser.parse_args()

    if not init_gemini():
        print("Khong khoi tao duoc Gemini. Kiem tra GEMINI_API_KEY.")
        return

    # Reset trang thai rate-limit de tranh doi qua lau khi chay batch CSV recovery
    try:
        gx._consecutive_429_count = 0
    except Exception:
        pass

    out_dir = Path(args.output_dir)
    if not out_dir.exists():
        print(f"Thu muc khong ton tai: {out_dir}")
        return

    targets: List[Path] = []
    if args.only_category_dir:
        cat_dir = out_dir / "theo_danh_muc"
        if cat_dir.exists():
            targets = sorted(cat_dir.glob("*.csv"))
    else:
        targets = sorted(out_dir.glob("**/*.csv"))

    # bo qua backup csv
    targets = [p for p in targets if not p.name.endswith(".bak")]
    if args.only_file:
        targets = [p for p in targets if p.name == args.only_file]

    print(f"Tim thay {len(targets)} CSV can xu ly")
    if not targets:
        return

    total_raw = 0
    total_recovered = 0
    total_kept_raw = 0

    for i, p in enumerate(targets, 1):
        # Moi file reset counter de tranh backoff bi day len qua cao
        try:
            gx._consecutive_429_count = 0
        except Exception:
            pass
        stats = process_csv(p, min_note_len=args.min_note_len)
        total_raw += stats["raw_rows"]
        total_recovered += stats["recovered_rows"]
        total_kept_raw += stats["kept_raw"]
        print(
            f"[{i}/{len(targets)}] {p.name}: "
            f"raw={stats['raw_rows']}, +recovered={stats['recovered_rows']}, "
            f"kept_raw={stats['kept_raw']}, rows_out={stats['written_rows']}"
        )

    print("-" * 70)
    print(f"TONG raw rows: {total_raw}")
    print(f"TONG recovered rows: {total_recovered}")
    print(f"TONG kept raw rows: {total_kept_raw}")
    print("Da ghi de CSV (co backup .bak lan dau).")


if __name__ == "__main__":
    main()


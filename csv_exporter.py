"""
Module 7: CSV Exporter - Xuất dữ liệu ra file CSV
Chức năng:
  - Xuất CSV với encoding UTF-8-BOM (để Excel mở đúng tiếng Việt)
  - Tùy chọn: 1 file tổng hợp hoặc chia theo danh mục
  - Tạo summary report
"""

import csv
import logging
from pathlib import Path
from typing import List, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)
RAW_MARKERS = ('[RAW TEXT]', '[OCR TEXT]')

# Thứ tự cột trong CSV output
CSV_COLUMNS = [
    ('danh_muc_ma', 'Mã danh mục'),
    ('danh_muc', 'Danh mục'),
    ('nha_cung_cap', 'Nhà cung cấp'),
    ('stt', 'STT'),
    ('nhom_vat_lieu', 'Nhóm vật liệu'),
    ('ten_vat_lieu', 'Tên vật liệu'),
    ('don_vi', 'Đơn vị'),
    ('tieu_chuan_ky_thuat', 'Tiêu chuẩn kỹ thuật'),
    ('quy_cach', 'Quy cách'),
    ('nha_san_xuat', 'Nhà sản xuất'),
    ('xuat_xu', 'Xuất xứ'),
    ('dieu_kien_thuong_mai', 'Điều kiện thương mại'),
    ('van_chuyen', 'Vận chuyển'),
    ('gia_chua_vat', 'Giá (chưa VAT)'),
    ('gia_co_vat', 'Giá (có VAT)'),
    ('ghi_chu', 'Ghi chú'),
    ('file_nguon', 'File nguồn'),
    ('loai_file', 'Loại file'),
]


def export_to_csv(records: List[Dict[str, str]], 
                  output_path: Path,
                  columns: List[tuple] = None) -> int:
    """
    Xuất dữ liệu ra file CSV.
    
    Args:
        records: Danh sách records đã chuẩn hóa
        output_path: Đường dẫn file CSV output
        columns: Danh sách cặp (field_name, display_name). Mặc định dùng CSV_COLUMNS
    
    Returns:
        Số records đã xuất
    """
    if not records:
        logger.warning("Không có dữ liệu để xuất")
        return 0
    
    if columns is None:
        columns = CSV_COLUMNS
    
    # Tạo thư mục nếu chưa có
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    field_names = [col[0] for col in columns]
    header_names = [col[1] for col in columns]
    
    try:
        # Dùng UTF-8-BOM để Excel mở đúng tiếng Việt
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
            
            # Viết header
            writer.writerow(header_names)
            
            # Viết dữ liệu
            count = 0
            for record in records:
                row = [record.get(field, '') for field in field_names]
                writer.writerow(row)
                count += 1
        
        logger.info(f"Đã xuất {count} dòng ra {output_path}")
        return count
    
    except Exception as e:
        logger.error(f"Lỗi xuất CSV: {e}")
        return 0


def export_by_category(records: List[Dict[str, str]], 
                       output_dir: Path) -> Dict[str, int]:
    """
    Xuất CSV chia theo danh mục.
    Mỗi danh mục 1 file riêng.
    
    Returns:
        Dict: {category_name: record_count}
    """
    # Nhóm records theo danh mục
    categories = {}
    for record in records:
        cat = record.get('danh_muc', 'Không xác định')
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(record)
    
    results = {}
    output_dir.mkdir(parents=True, exist_ok=True)
    
    for cat_name, cat_records in categories.items():
        # Tạo tên file an toàn
        safe_name = cat_name.replace('/', '_').replace('\\', '_')
        safe_name = safe_name.replace(':', '_').replace('*', '_')
        safe_name = safe_name.strip()
        if not safe_name:
            safe_name = 'khong_xac_dinh'
        
        output_path = output_dir / f"{safe_name}.csv"
        count = export_to_csv(cat_records, output_path)
        results[cat_name] = count
    
    return results


def generate_report(all_records: List[Dict[str, str]], 
                    processing_stats: Dict[str, Any] = None,
                    output_path: Path = None) -> str:
    """
    Tạo báo cáo tổng kết.
    """
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    lines = [
        "=" * 70,
        f"  BÁO CÁO TRÍCH XUẤT DỮ LIỆU VLXD",
        f"  Thời gian: {now}",
        "=" * 70,
        "",
        f"  TỔNG SỐ RECORDS: {len(all_records)}",
    ]
    
    # Thống kê theo danh mục
    cat_stats = {}
    for rec in all_records:
        cat = rec.get('danh_muc', 'Không xác định')
        cat_stats[cat] = cat_stats.get(cat, 0) + 1
    
    lines.append("")
    lines.append("  THỐNG KÊ THEO DANH MỤC:")
    lines.append("-" * 70)
    for cat, count in sorted(cat_stats.items()):
        lines.append(f"    {cat}: {count} records")
    
    # Thống kê theo loại file
    type_stats = {}
    for rec in all_records:
        ft = rec.get('loai_file', '?')
        type_stats[ft] = type_stats.get(ft, 0) + 1
    
    lines.append("")
    lines.append("  THỐNG KÊ THEO LOẠI FILE:")
    lines.append("-" * 70)
    for ft, count in sorted(type_stats.items()):
        lines.append(f"    {ft}: {count} records")
    
    # Thống kê xử lý
    if processing_stats:
        lines.append("")
        lines.append("  THỐNG KÊ XỬ LÝ:")
        lines.append("-" * 70)
        for key, val in processing_stats.items():
            lines.append(f"    {key}: {val}")
    
    # Thống kê raw text (file không trích xuất được bảng)
    raw_count = sum(
        1
        for rec in all_records
        if any(marker in rec.get('ten_vat_lieu', '') for marker in RAW_MARKERS)
    )
    if raw_count:
        lines.append("")
        lines.append(f"  LƯU Ý: {raw_count} records là raw text (không trích xuất được bảng)")
    
    lines.append("")
    lines.append("=" * 70)
    
    report = '\n'.join(lines)
    
    # Lưu ra file nếu có đường dẫn
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report)
    
    return report

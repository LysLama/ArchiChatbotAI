"""
VLXD Data Extraction Tool - Main Orchestrator
===============================================
Tool trích xuất dữ liệu giá vật liệu xây dựng từ các file PDF, Excel, Word
và xuất ra file CSV.

Sử dụng:
    python main.py                          # Chạy mặc định (xuất 1 file tổng hợp)
    python main.py --split-by-category      # Xuất chia theo danh mục
    python main.py --output-dir output      # Chỉ định thư mục output
    python main.py --only-excel             # Chỉ xử lý file Excel
    python main.py --verbose                # Hiển thị chi tiết
"""

import sys
import time
import logging
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Any

from tqdm import tqdm

# Import các module
from scanner import scan_directory, ScanResult, FileInfo
from excel_extractor import extract_excel
from pdf_extractor import extract_pdf
from word_extractor import extract_word
from normalizer import normalize_records
from csv_exporter import export_to_csv, export_by_category, generate_report
from post_recovery import recover_raw_records

RAW_MARKERS = ('[RAW TEXT]', '[OCR TEXT]')


# ============================================================
# Cấu hình mặc định
# ============================================================
DEFAULT_DATA_DIR = r"D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end\BẢNG GIÁ"
DEFAULT_OUTPUT_DIR = r"D:\Procj\Doan\Extract_data\output"


def setup_logging(verbose: bool = False, log_file: Optional[str] = None):
    """Thiết lập logging."""
    level = logging.DEBUG if verbose else logging.INFO
    
    handlers = [logging.StreamHandler(sys.stdout)]
    
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding='utf-8'))
    
    logging.basicConfig(
        level=level,
        format='%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%H:%M:%S',
        handlers=handlers,
    )


def process_file(file_info: FileInfo, enable_ocr: bool = True, use_gemini: bool = True) -> list:
    """
    Xử lý 1 file và trả về danh sách records đã chuẩn hóa.
    """
    logger = logging.getLogger(__name__)
    
    try:
        # Trích xuất dữ liệu dựa trên loại file
        if file_info.file_type == 'excel':
            raw_records = extract_excel(file_info.path)
        elif file_info.file_type == 'pdf':
            raw_records = extract_pdf(file_info.path, enable_ocr=enable_ocr, use_gemini=use_gemini)
            # Cứu dữ liệu cho các record raw OCR bị dồn chuỗi
            if use_gemini:
                raw_records = recover_raw_records(raw_records, file_info.path)
        elif file_info.file_type == 'word':
            raw_records = extract_word(file_info.path)
        else:
            logger.warning(f"  Không hỗ trợ loại file: {file_info.file_type}")
            return []
        
        if not raw_records:
            logger.debug(f"  Không trích xuất được dữ liệu: {file_info.filename}")
            return []
        
        # Chuẩn hóa dữ liệu
        normalized = normalize_records(
            raw_records,
            category_code=file_info.category_code,
            category_name=file_info.category_name,
            vendor=file_info.vendor_folder,
            source_file=file_info.filename,
            file_type=file_info.file_type,
        )
        
        return normalized
    
    except Exception as e:
        logger.error(f"  LỖI xử lý file {file_info.filename}: {e}")
        return []


def run_extraction(data_dir: str, 
                   output_dir: str,
                   split_by_category: bool = False,
                   only_types: Optional[List[str]] = None,
                   verbose: bool = False,
                   enable_ocr: bool = True,
                   use_gemini: bool = True):
    """
    Chạy toàn bộ quá trình trích xuất.
    
    Args:
        data_dir: Thư mục chứa dữ liệu gốc
        output_dir: Thư mục xuất kết quả
        split_by_category: True = tách file theo danh mục
        only_types: Chỉ xử lý loại file cụ thể ('excel', 'pdf', 'word')
        verbose: Hiển thị chi tiết
    """
    logger = logging.getLogger(__name__)
    start_time = time.time()
    
    # ============================================================
    # PHASE 1: Quét thư mục
    # ============================================================
    print("\n" + "=" * 60)
    print("  VLXD DATA EXTRACTION TOOL")
    print("  Công cụ trích xuất dữ liệu giá VLXD")
    print("=" * 60)
    
    print(f"\n[1/4] Đang quét thư mục...")
    scan_result = scan_directory(data_dir)
    
    if not scan_result.files:
        print("  Không tìm thấy file nào để xử lý!")
        return
    
    # Lọc theo loại file nếu cần
    files_to_process = scan_result.files
    if only_types:
        files_to_process = [f for f in files_to_process if f.file_type in only_types]
    
    print(scan_result.summary())
    
    if only_types:
        print(f"\n  * Chỉ xử lý: {', '.join(only_types)}")
        print(f"  * Số file sẽ xử lý: {len(files_to_process)}")
    
    if enable_ocr:
        from pdf_extractor import _OCR_AVAILABLE, _GEMINI_AVAILABLE
        if use_gemini and _GEMINI_AVAILABLE:
            from gemini_extractor import init_gemini
            if init_gemini():
                print(f"  * PDF Scan: Gemini Vision (free tier) ★")
            else:
                print(f"  * PDF Scan: Gemini cần API key - dùng OCR fallback")
                if _OCR_AVAILABLE:
                    print(f"  * OCR fallback: Tesseract")
        elif _OCR_AVAILABLE:
            print(f"  * PDF Scan: OCR (Tesseract)")
        else:
            print(f"  * PDF Scan: KHÔNG CÓ CÔNG CỤ (set GEMINI_API_KEY hoặc cài Tesseract)")
    else:
        print(f"  * OCR/Gemini: TẮT")
    
    # ============================================================
    # PHASE 2: Trích xuất dữ liệu
    # ============================================================
    print(f"\n[2/4] Đang trích xuất dữ liệu từ {len(files_to_process)} file...")
    
    all_records = []
    stats: dict[str, Any] = {
        'files_total': len(files_to_process),
        'files_success': 0,
        'files_empty': 0,
        'files_error': 0,
        'records_total': 0,
        'records_structured': 0,
        'records_raw_text': 0,
    }
    
    error_files = []
    empty_files = []
    
    for file_info in tqdm(files_to_process, desc="  Xử lý", unit="file", ncols=80):
        records = process_file(file_info, enable_ocr=enable_ocr, use_gemini=use_gemini)
        
        if records:
            all_records.extend(records)
            stats['files_success'] += 1
            stats['records_total'] += len(records)
            
            # Đếm structured vs raw text vs gemini
            for rec in records:
                if '[RAW TEXT]' in rec.get('ten_vat_lieu', '') or '[OCR TEXT]' in rec.get('ten_vat_lieu', ''):
                    stats['records_raw_text'] += 1
                else:
                    stats['records_structured'] += 1
        else:
            empty_files.append(file_info.filename)
            stats['files_empty'] += 1
    
    print(f"\n  Trích xuất xong!")
    print(f"  - File thành công: {stats['files_success']}")
    print(f"  - File trống/không có bảng: {stats['files_empty']}")
    print(f"  - Records tổng: {stats['records_total']}")
    print(f"    + Structured: {stats['records_structured']}")
    print(f"    + Raw text: {stats['records_raw_text']}")
    
    if not all_records:
        print("\n  Không có dữ liệu để xuất!")
        return
    
    # ============================================================
    # PHASE 3: Xuất CSV
    # ============================================================
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    print(f"\n[3/4] Đang xuất CSV...")
    
    # Lọc bỏ raw text records cho file CSV chính
    structured_records = [
        r for r in all_records
        if not any(marker in r.get('ten_vat_lieu', '') for marker in RAW_MARKERS)
    ]
    raw_text_records = [
        r for r in all_records
        if any(marker in r.get('ten_vat_lieu', '') for marker in RAW_MARKERS)
    ]
    
    if split_by_category:
        results = export_by_category(structured_records, output_path / "theo_danh_muc")
        print(f"  Đã xuất {len(results)} file CSV theo danh mục:")
        for cat, count in sorted(results.items()):
            print(f"    - {cat}: {count} records")
    else:
        # Xuất 1 file tổng hợp
        main_csv = output_path / "vlxd_tong_hop.csv"
        count = export_to_csv(structured_records, main_csv)
        print(f"  Đã xuất {count} records ra {main_csv}")
    
    # Xuất raw text records ra file riêng (nếu có)
    if raw_text_records:
        raw_csv = output_path / "vlxd_raw_text.csv"
        raw_count = export_to_csv(raw_text_records, raw_csv)
        print(f"  Đã xuất {raw_count} raw text records ra {raw_csv}")
    
    # ============================================================
    # PHASE 4: Báo cáo
    # ============================================================
    elapsed = time.time() - start_time
    stats['elapsed_seconds'] = round(elapsed, 1)
    
    print(f"\n[4/4] Tạo báo cáo...")
    
    report_path = output_path / "bao_cao.txt"
    report = generate_report(all_records, stats, report_path)
    print(report)
    
    # Log file lỗi/trống
    if empty_files:
        error_log = output_path / "files_empty.txt"
        with open(error_log, 'w', encoding='utf-8') as f:
            f.write("Danh sách file không trích xuất được dữ liệu:\n\n")
            for fn in empty_files:
                f.write(f"  - {fn}\n")
        print(f"\n  Danh sách file trống: {error_log}")
    
    print(f"\n  Hoàn tất trong {elapsed:.1f} giây!")
    print(f"  Output: {output_path}")
    print("=" * 60)


def main():
    """Entry point với CLI arguments."""
    parser = argparse.ArgumentParser(
        description='VLXD Data Extraction Tool - Trích xuất dữ liệu giá VLXD',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    parser.add_argument(
        '--data-dir', '-d',
        default=DEFAULT_DATA_DIR,
        help=f'Thư mục chứa dữ liệu (mặc định: {DEFAULT_DATA_DIR})'
    )
    
    parser.add_argument(
        '--output-dir', '-o',
        default=DEFAULT_OUTPUT_DIR,
        help=f'Thư mục xuất kết quả (mặc định: {DEFAULT_OUTPUT_DIR})'
    )
    
    parser.add_argument(
        '--split-by-category', '-s',
        action='store_true',
        help='Xuất CSV chia theo danh mục (mỗi danh mục 1 file)'
    )
    
    parser.add_argument(
        '--only-excel',
        action='store_true',
        help='Chỉ xử lý file Excel'
    )
    
    parser.add_argument(
        '--only-pdf',
        action='store_true',
        help='Chỉ xử lý file PDF'
    )
    
    parser.add_argument(
        '--only-word',
        action='store_true',
        help='Chỉ xử lý file Word'
    )
    
    parser.add_argument(
        '--no-ocr',
        action='store_true',
        help='Tắt OCR cho PDF scan (nhanh hơn nhưng bỏ qua PDF scan)'
    )
    
    parser.add_argument(
        '--no-gemini',
        action='store_true',
        help='Tắt Gemini Vision (chỉ dùng OCR Tesseract cho PDF scan)'
    )
    
    parser.add_argument(
        '--gemini-model',
        default='gemini-2.5-flash-lite',
        help='Model Gemini sử dụng (mặc định: gemini-2.5-flash-lite cho free tier)'
    )
    
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Hiển thị chi tiết (debug)'
    )
    
    args = parser.parse_args()
    
    # Setup logging
    log_file = str(Path(args.output_dir) / "extraction.log")
    setup_logging(verbose=args.verbose, log_file=log_file)
    
    # Xác định loại file cần xử lý
    only_types: Optional[List[str]] = None
    if args.only_excel:
        only_types = ['excel']
    elif args.only_pdf:
        only_types = ['pdf']
    elif args.only_word:
        only_types = ['word']
    
    # Chạy
    run_extraction(
        data_dir=args.data_dir,
        output_dir=args.output_dir,
        split_by_category=args.split_by_category,
        only_types=only_types,
        verbose=args.verbose,
        enable_ocr=not args.no_ocr,
        use_gemini=not args.no_gemini,
    )


if __name__ == '__main__':
    main()

"""
Module 1: Scanner - Quét thư mục và phân loại file
Chức năng:
  - Quét toàn bộ thư mục BẢNG GIÁ
  - Phân loại file theo type (PDF/Excel/DOC)
  - Lọc bỏ file rác (.tmp, ~$*, Thumbs.db, Desktop.ini)
  - Xác định danh mục (category) từ tên thư mục cha
  - Tạo inventory tất cả file cần xử lý
"""

import os
import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional


# File extensions to process
EXCEL_EXTENSIONS = {'.xlsx', '.xls'}
PDF_EXTENSIONS = {'.pdf'}
WORD_EXTENSIONS = {'.doc', '.docx'}

# Files/patterns to skip
SKIP_PATTERNS = {
    'thumbs.db',
    'desktop.ini',
}
SKIP_PREFIXES = ('~$', '~WRL')
SKIP_EXTENSIONS = {'.tmp', '.db', '.ini', '.lnk'}


@dataclass
class FileInfo:
    """Thông tin chi tiết về 1 file cần xử lý."""
    path: Path                    # Đường dẫn đầy đủ
    filename: str                 # Tên file
    extension: str                # Phần mở rộng (.pdf, .xlsx, ...)
    file_type: str                # Loại: 'excel', 'pdf', 'word'
    category_code: str            # Mã danh mục (vd: "1", "2", "12")
    category_name: str            # Tên danh mục (vd: "THÉP", "XI MĂNG")
    vendor_folder: str            # Tên thư mục nhà cung cấp
    file_size: int                # Kích thước file (bytes)
    
    def __repr__(self):
        return f"FileInfo({self.file_type}: {self.category_name}/{self.filename})"


@dataclass
class ScanResult:
    """Kết quả quét thư mục."""
    files: List[FileInfo] = field(default_factory=list)
    skipped_files: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    
    @property
    def excel_files(self) -> List[FileInfo]:
        return [f for f in self.files if f.file_type == 'excel']
    
    @property
    def pdf_files(self) -> List[FileInfo]:
        return [f for f in self.files if f.file_type == 'pdf']
    
    @property
    def word_files(self) -> List[FileInfo]:
        return [f for f in self.files if f.file_type == 'word']
    
    def summary(self) -> str:
        """Tạo báo cáo tổng kết quét."""
        lines = [
            "=" * 60,
            "  KẾT QUẢ QUÉT THƯ MỤC",
            "=" * 60,
            f"  Tổng file cần xử lý: {len(self.files)}",
            f"    - Excel (.xlsx/.xls): {len(self.excel_files)}",
            f"    - PDF (.pdf):         {len(self.pdf_files)}",
            f"    - Word (.doc/.docx):  {len(self.word_files)}",
            f"  File bị bỏ qua:        {len(self.skipped_files)}",
            f"  Lỗi:                    {len(self.errors)}",
            "-" * 60,
        ]
        
        # Thống kê theo danh mục
        categories = {}
        for f in self.files:
            key = f"{f.category_code}. {f.category_name}"
            if key not in categories:
                categories[key] = {'excel': 0, 'pdf': 0, 'word': 0}
            categories[key][f.file_type] += 1
        
        lines.append("  THỐNG KÊ THEO DANH MỤC:")
        lines.append("-" * 60)
        for cat_name in sorted(categories.keys(), key=lambda x: int(re.search(r'\d+', x).group()) if re.search(r'\d+', x) else 0):
            counts = categories[cat_name]
            total = sum(counts.values())
            lines.append(f"  {cat_name}: {total} file "
                        f"(Excel:{counts['excel']}, PDF:{counts['pdf']}, Word:{counts['word']})")
        
        lines.append("=" * 60)
        return "\n".join(lines)


def parse_category_from_path(dir_name: str) -> tuple:
    """
    Phân tích mã và tên danh mục từ tên thư mục.
    Ví dụ: "1.THÉP" -> ("1", "THÉP")
            "2. XI MĂNG" -> ("2", "XI MĂNG")
            "12. BÊ TÔNG NHỰA NÓNG" -> ("12", "BÊ TÔNG NHỰA NÓNG")
    """
    # Pattern: số + dấu chấm + (tùy chọn khoảng trắng) + tên
    match = re.match(r'^(\d+)\.\s*(.+)$', dir_name.strip())
    if match:
        return match.group(1), match.group(2).strip()
    return ("unknown", dir_name)


def should_skip_file(filename: str, extension: str) -> bool:
    """Kiểm tra xem file có nên bỏ qua không."""
    # Bỏ qua file tạm
    if filename.lower() in SKIP_PATTERNS:
        return True
    
    # Bỏ qua file có prefix đặc biệt
    for prefix in SKIP_PREFIXES:
        if filename.startswith(prefix):
            return True
    
    # Bỏ qua extension không hỗ trợ
    if extension.lower() in SKIP_EXTENSIONS:
        return True
    
    return False


def get_file_type(extension: str) -> Optional[str]:
    """Xác định loại file từ extension."""
    ext = extension.lower()
    if ext in EXCEL_EXTENSIONS:
        return 'excel'
    elif ext in PDF_EXTENSIONS:
        return 'pdf'
    elif ext in WORD_EXTENSIONS:
        return 'word'
    return None


def scan_directory(base_dir: str) -> ScanResult:
    """
    Quét toàn bộ thư mục BẢNG GIÁ và trả về danh sách file cần xử lý.
    
    Cấu trúc thư mục mong đợi:
      BẢNG GIÁ/
        1.THÉP/
          TAP DOAN HOA SEN/
            file1.pdf
            file2.xlsx
        2. XI MĂNG/
          749. PT CTy XM Thăng Long/
            file1.pdf
            file2.xlsx
        ...
    """
    result = ScanResult()
    base_path = Path(base_dir)
    
    if not base_path.exists():
        result.errors.append(f"Thư mục không tồn tại: {base_dir}")
        return result
    
    # Duyệt qua các thư mục danh mục (level 1)
    for category_dir in sorted(base_path.iterdir()):
        if not category_dir.is_dir():
            continue
        
        category_code, category_name = parse_category_from_path(category_dir.name)
        
        # Duyệt qua tất cả file trong thư mục danh mục (bao gồm cả thư mục con)
        for root, dirs, files in os.walk(category_dir):
            root_path = Path(root)
            
            # Xác định vendor folder
            # Nếu đang ở level 1 (trực tiếp trong category_dir) -> vendor = category_dir.name
            # Nếu ở level sâu hơn -> vendor = thư mục con đầu tiên sau category_dir
            rel_path = root_path.relative_to(category_dir)
            if str(rel_path) == '.':
                vendor_folder = category_dir.name
            else:
                vendor_folder = rel_path.parts[0]
            
            for filename in files:
                file_path = root_path / filename
                extension = file_path.suffix
                
                # Kiểm tra có nên bỏ qua không
                if should_skip_file(filename, extension):
                    result.skipped_files.append(str(file_path))
                    continue
                
                # Xác định loại file
                file_type = get_file_type(extension)
                if file_type is None:
                    result.skipped_files.append(str(file_path))
                    continue
                
                # Lấy kích thước file
                try:
                    file_size = file_path.stat().st_size
                except OSError:
                    file_size = 0
                
                file_info = FileInfo(
                    path=file_path,
                    filename=filename,
                    extension=extension.lower(),
                    file_type=file_type,
                    category_code=category_code,
                    category_name=category_name,
                    vendor_folder=vendor_folder,
                    file_size=file_size,
                )
                result.files.append(file_info)
    
    return result


# ============================================================
# Test trực tiếp
# ============================================================
if __name__ == "__main__":
    DATA_DIR = r"D:\Procj\Doan\Extract_data\CÔNG BỐ GIÁ VLXD QUÝ 4-2025-end\BẢNG GIÁ"
    
    print("Đang quét thư mục...")
    result = scan_directory(DATA_DIR)
    print(result.summary())
    
    # In chi tiết một số file mẫu
    print("\n--- MẪU FILE EXCEL ---")
    for f in result.excel_files[:5]:
        print(f"  {f.category_name} | {f.vendor_folder} | {f.filename}")
    
    print("\n--- MẪU FILE PDF ---")
    for f in result.pdf_files[:5]:
        print(f"  {f.category_name} | {f.vendor_folder} | {f.filename}")
    
    print("\n--- MẪU FILE WORD ---")
    for f in result.word_files[:5]:
        print(f"  {f.category_name} | {f.vendor_folder} | {f.filename}")

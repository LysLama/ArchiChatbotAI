import hashlib
from typing import Any, Dict

import pandas as pd


CSV_TO_INTERNAL = {
    "Mã danh mục": "ma_danh_muc",
    "Danh mục": "danh_muc",
    "Nhà cung cấp": "nha_cung_cap",
    "STT": "stt",
    "Nhóm vật liệu": "nhom_vat_lieu",
    "Tên vật liệu": "ten_vat_lieu",
    "Đơn vị": "don_vi",
    "Tiêu chuẩn kỹ thuật": "tieu_chuan_ky_thuat",
    "Quy cách": "quy_cach",
    "Nhà sản xuất": "nha_san_xuat",
    "Xuất xứ": "xuat_xu",
    "Điều kiện thương mại": "dieu_kien_thuong_mai",
    "Vận chuyển": "van_chuyen",
    "Giá (chưa VAT)": "gia_chua_vat",
    "Giá (có VAT)": "gia_co_vat",
    "Ghi chú": "ghi_chu",
    "File nguồn": "source_file",
    "Loại file": "loai_file",
}


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    if pd.isna(value):
        return ""
    return str(value).strip()


def _clean_num(value: Any):
    if value is None:
        return None
    try:
        if isinstance(value, str):
            value = value.strip()
            if "." in value and "," in value:
                if value.rfind(",") > value.rfind("."):
                    value = value.replace(".", "").replace(",", ".")
                else:
                    value = value.replace(",", "")
            elif "." in value:
                parts = value.split(".")
                if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
                    value = "".join(parts)
            elif "," in value:
                parts = value.split(",")
                if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
                    value = "".join(parts)
                else:
                    value = value.replace(",", ".")
        if value == "":
            return None
        if pd.isna(value):
            return None
        as_float = float(value)
        if pd.isna(as_float):
            return None
        return int(as_float) if as_float.is_integer() else as_float
    except (TypeError, ValueError):
        return None


def normalize_row(row: pd.Series) -> Dict[str, Any]:
    output: Dict[str, Any] = {}
    for csv_col, internal_col in CSV_TO_INTERNAL.items():
        value = row.get(csv_col, "")
        if internal_col in {"gia_chua_vat", "gia_co_vat"}:
            output[internal_col] = _clean_num(value)
        elif internal_col == "stt":
            stt = _clean_num(value)
            output[internal_col] = stt if isinstance(stt, int) else None
        else:
            output[internal_col] = _clean_str(value)
    return output


def _fmt(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def build_chunk_text(metadata: Dict[str, Any]) -> str:
    return (
        "Thong tin vat lieu xay dung:\n"
        f"- Danh muc: {_fmt(metadata.get('danh_muc', ''))}\n"
        f"- Nhom vat lieu: {_fmt(metadata.get('nhom_vat_lieu', ''))}\n"
        f"- Ten vat lieu: {_fmt(metadata.get('ten_vat_lieu', ''))}\n"
        f"- Quy cach: {_fmt(metadata.get('quy_cach', ''))}\n"
        f"- Tieu chuan ky thuat: {_fmt(metadata.get('tieu_chuan_ky_thuat', ''))}\n"
        f"- Don vi: {_fmt(metadata.get('don_vi', ''))}\n"
        f"- Nha cung cap: {_fmt(metadata.get('nha_cung_cap', ''))}\n"
        f"- Nha san xuat: {_fmt(metadata.get('nha_san_xuat', ''))}\n"
        f"- Xuat xu: {_fmt(metadata.get('xuat_xu', ''))}\n"
        f"- Dieu kien thuong mai: {_fmt(metadata.get('dieu_kien_thuong_mai', ''))}\n"
        f"- Van chuyen: {_fmt(metadata.get('van_chuyen', ''))}\n"
        f"- Gia chua VAT: {_fmt(metadata.get('gia_chua_vat', ''))}\n"
        f"- Gia co VAT: {_fmt(metadata.get('gia_co_vat', ''))}\n"
        f"- Ghi chu: {_fmt(metadata.get('ghi_chu', ''))}\n"
        f"- Nguon du lieu: {_fmt(metadata.get('source_file', ''))} ({_fmt(metadata.get('loai_file', ''))})"
    )


def make_chunk_id(metadata: Dict[str, Any]) -> str:
    raw_key = "|".join(
        [
            metadata.get("source_file", ""),
            str(metadata.get("stt", "")),
            metadata.get("ten_vat_lieu", ""),
            metadata.get("quy_cach", ""),
            metadata.get("nha_cung_cap", ""),
        ]
    )
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    return f"vlxd-{digest[:24]}"

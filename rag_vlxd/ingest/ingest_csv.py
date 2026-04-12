import argparse
import json
from pathlib import Path
from typing import Dict, Iterable, List

import pandas as pd
import requests

from chunker import build_chunk_text, make_chunk_id, normalize_row
from config import IngestConfig, load_config


class BatchPushError(Exception):
    def __init__(self, status_code: int, body: str):
        super().__init__(f"HTTP {status_code}: {body}")
        self.status_code = status_code
        self.body = body


def read_csv(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    try:
        return pd.read_csv(csv_path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(csv_path, encoding="utf-8")


def row_to_chunk(row: pd.Series) -> Dict:
    metadata = normalize_row(row)
    return {
        "id": make_chunk_id(metadata),
        "text": build_chunk_text(metadata),
        "metadata": metadata,
    }


def chunk_batches(items: List[Dict], batch_size: int) -> Iterable[List[Dict]]:
    for i in range(0, len(items), batch_size):
        yield items[i : i + batch_size]


def push_batch(config: IngestConfig, batch: List[Dict]) -> Dict:
    url = f"{config.api_base_url}/ingest"
    headers = {
        "Authorization": f"Bearer {config.api_token}",
        "Content-Type": "application/json",
    }
    payload = {"chunks": batch}
    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=config.timeout_seconds,
    )
    if response.status_code >= 400:
        raise BatchPushError(response.status_code, response.text)
    return response.json()


def push_with_split(config: IngestConfig, batch: List[Dict], label: str) -> int:
    try:
        result = push_batch(config, batch)
        upserted = int(result.get("upserted", len(batch)))
        print(f"{label}: upserted={upserted}")
        return upserted
    except BatchPushError as exc:
        is_retryable = exc.status_code >= 500
        if not is_retryable or len(batch) == 1:
            bad_id = batch[0].get("id") if batch else "unknown"
            print(f"{label}: failed status={exc.status_code}, id={bad_id}, body={exc.body[:400]}")
            return 0

        mid = len(batch) // 2
        left = batch[:mid]
        right = batch[mid:]
        print(
            f"{label}: transient failure status={exc.status_code}, split {len(batch)} -> "
            f"{len(left)} + {len(right)}"
        )
        return push_with_split(config, left, f"{label}.L") + push_with_split(
            config, right, f"{label}.R"
        )
    except requests.RequestException as exc:
        if len(batch) == 1:
            bad_id = batch[0].get("id") if batch else "unknown"
            print(f"{label}: request exception, id={bad_id}, err={str(exc)}")
            return 0
        mid = len(batch) // 2
        left = batch[:mid]
        right = batch[mid:]
        print(f"{label}: request exception, split {len(batch)} -> {len(left)} + {len(right)}")
        return push_with_split(config, left, f"{label}.L") + push_with_split(
            config, right, f"{label}.R"
        )


def main():
    parser = argparse.ArgumentParser(description="Ingest VLXD CSV into RAG vector DB.")
    parser.add_argument(
        "--csv-path",
        type=str,
        required=True,
        help="Path to vlxd_tong_hop.csv",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print first 3 chunks only, without calling API.",
    )
    args = parser.parse_args()

    config = load_config()
    df = read_csv(Path(args.csv_path))
    chunks = [row_to_chunk(row) for _, row in df.iterrows()]

    print(f"Loaded {len(chunks)} chunks from CSV.")
    if args.dry_run:
        print(json.dumps(chunks[:3], ensure_ascii=False, indent=2))
        return

    total_upserted = 0
    for index, batch in enumerate(chunk_batches(chunks, config.batch_size), start=1):
        upserted = push_with_split(config, batch, f"Batch {index}")
        total_upserted += upserted

    print(f"Done. Total upserted: {total_upserted}")


if __name__ == "__main__":
    main()

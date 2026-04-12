import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class IngestConfig:
    api_base_url: str
    api_token: str
    batch_size: int = 50
    timeout_seconds: int = 30


def load_config() -> IngestConfig:
    load_dotenv()
    api_base_url = os.getenv("RAG_API_BASE_URL", "").strip()
    api_token = os.getenv("RAG_API_TOKEN", "").strip()
    batch_size = int(os.getenv("RAG_BATCH_SIZE", "50"))
    timeout_seconds = int(os.getenv("RAG_TIMEOUT_SECONDS", "30"))

    if not api_base_url:
        raise ValueError("Missing RAG_API_BASE_URL in environment.")
    if not api_token:
        raise ValueError("Missing RAG_API_TOKEN in environment.")

    return IngestConfig(
        api_base_url=api_base_url.rstrip("/"),
        api_token=api_token,
        batch_size=batch_size,
        timeout_seconds=timeout_seconds,
    )

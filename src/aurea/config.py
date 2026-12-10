"""Configuration management for the AUREA auditing pipeline."""

from dataclasses import dataclass
import os
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass
class AuditConfig:
    """Runtime configuration for an AUREA platform audit."""

    target_url: str = os.getenv("AUREA_TARGET_URL", "https://www.pagopa.gov.it/")
    headless: bool = False
    manual_wait_ms: int = 15000
    navigation_timeout_ms: int = 45000
    requests_timeout_s: int = 30
    verify_ssl: bool = True
    cross_browser: bool = True
    cross_browser_engines: tuple = ("firefox", "webkit")

    # Local LLM (Ollama) settings
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3")
    ollama_timeout_s: int = int(os.getenv("OLLAMA_TIMEOUT", "400"))

    # Local reporting
    output_dir: str = "reports"

    # Optional Measurify REST API streaming
    measurify_domain: Optional[str] = os.getenv("MEASURIFY_DOMAIN") or None
    measurify_measurement_id: Optional[str] = os.getenv("MEASURIFY_MEASUREMENT_ID") or None
    measurify_device_id: Optional[str] = os.getenv("MEASURIFY_DEVICE_ID") or None
    measurify_token: Optional[str] = os.getenv("MEASURIFY_TOKEN") or None

    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    )

    def normalized_target_url(self) -> str:
        """Ensure target URL ends with a single trailing slash."""
        return self.target_url.rstrip("/") + "/"

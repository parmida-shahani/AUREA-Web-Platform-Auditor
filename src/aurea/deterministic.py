"""Stage 2: Deterministic Python validation rules for API behavior and bot protection."""

from dataclasses import dataclass
import re
import time
from typing import List

import requests
import urllib3

from .config import AuditConfig


TRACKING_KEYWORDS = ("track", "log", "analytics", "telemetry", "event")
BOT_BLOCK_STATUS_CODES = {401, 403, 405, 406, 429}


@dataclass
class DeterministicAuditResult:
    """Outputs of rule-based API and security checks."""

    tested_endpoint: str = ""
    api_versioning: int = 0
    api_json_format: int = 0
    api_schema_valid: int = 0
    api_idempotency: int = 0
    api_security_auth: int = 0
    bot_status_code: int = 0
    response_time_ms: int = 0
    error_404_text: str = ""
    error_400_text: str = ""
    error_500_text: str = ""


class DeterministicValidator:
    """Runs fast, rule-based HTTP checks against an intercepted platform API endpoint."""

    def __init__(self, config: AuditConfig) -> None:
        self.config = config
        if not self.config.verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    @staticmethod
    def select_target_endpoint(captured_apis: List[str], target_url: str) -> str:
        """Pick the first non-telemetry intercepted API endpoint, with fallback."""
        fallback = target_url.rstrip("/") + "/api/v1/test"
        if not captured_apis:
            return fallback

        for url in captured_apis:
            lowered = url.lower()
            if not any(kw in lowered for kw in TRACKING_KEYWORDS):
                return url

        return captured_apis[0]

    @staticmethod
    def has_api_versioning(url: str) -> int:
        """Detect standard URI versioning segments such as /v1/ or /v2/."""
        return 1 if re.search(r"/v\d+/", url) else 0

    @staticmethod
    def is_bot_blocked(status_code: int, response_text: str) -> int:
        """Evaluate whether a suspicious User-Agent request was blocked or restricted."""
        if status_code in BOT_BLOCK_STATUS_CODES:
            return 1
        if status_code == 200 and len(response_text) < 1000:
            return 1
        return 0

    def run(self, captured_apis: List[str]) -> DeterministicAuditResult:
        """Execute deterministic API structure, idempotency, bot, and error-capture tests."""
        result = DeterministicAuditResult()
        test_api = self.select_target_endpoint(captured_apis, self.config.normalized_target_url())
        result.tested_endpoint = test_api
        result.api_versioning = self.has_api_versioning(test_api)

        timeout = self.config.requests_timeout_s
        verify = self.config.verify_ssl

        try:
            # Primary request: response time, JSON header, schema parsing
            start_req = time.time()
            r1 = requests.get(test_api, timeout=timeout, verify=verify)
            result.response_time_ms = round((time.time() - start_req) * 1000)

            if "json" in r1.headers.get("Content-Type", "").lower():
                result.api_json_format = 1

            try:
                r1.json()
                result.api_schema_valid = 1
            except ValueError:
                result.api_schema_valid = 0

            # Duplicate GET request: idempotency check
            r2 = requests.get(test_api, timeout=timeout, verify=verify)
            if r2.status_code == r1.status_code and len(r2.text) == len(r1.text):
                result.api_idempotency = 1

            # Bot detection check with modified User-Agent
            r3 = requests.get(
                test_api,
                headers={"User-Agent": "BadBot/1.0"},
                timeout=timeout,
                verify=verify,
            )
            result.bot_status_code = r3.status_code
            result.api_security_auth = self.is_bot_blocked(r3.status_code, r3.text)

            # Benign fault probes to capture error response snippets for semantic review
            r404 = requests.get(f"{test_api}/err404", timeout=timeout, verify=verify)
            result.error_404_text = r404.text[:100]

            r400 = requests.get(f"{test_api}?err=::::", timeout=timeout, verify=verify)
            result.error_400_text = r400.text[:100]

            r500 = requests.get(f"{test_api}/internal", timeout=timeout, verify=verify)
            result.error_500_text = r500.text[:100]
        except requests.RequestException as exc:
            print(f"[!] Deterministic API probe encountered an error: {exc}", flush=True)

        return result

"""Stages 3-5: Local LLM semantic reasoning via Ollama (Llama 3)."""

from dataclasses import dataclass, field
import re
from typing import List, Optional

import requests

from .config import AuditConfig


@dataclass
class SemanticAuditResult:
    """Structured binary outputs and executive summary produced by the local LLM."""

    legal_scores: List[int] = field(default_factory=lambda: [0, 0, 0, 0, 0])
    api_scores: List[int] = field(default_factory=lambda: [0, 0, 0, 0, 0, 0])
    error_handling_combined: int = 0
    executive_summary: str = "Audit completed."
    raw_legal_output: str = ""
    raw_api_output: str = ""


class SemanticAuditor:
    """Invokes a locally hosted Ollama model with constrained zero-shot prompts."""

    def __init__(self, config: AuditConfig) -> None:
        self.config = config

    @staticmethod
    def parse_binary_scores(raw_output: str, expected_count: int) -> List[int]:
        """Extract standalone binary digits (0/1) with safe zero-padding fallback."""
        matches = re.findall(r"\b[01]\b", raw_output or "")
        if len(matches) < expected_count:
            matches.extend(["0"] * (expected_count - len(matches)))
        return [int(digit) for digit in matches[:expected_count]]

    @staticmethod
    def combine_error_readability(api_scores: List[int]) -> int:
        """Return 1 only if 404, 400, and 500 error responses are all classified as readable."""
        if len(api_scores) < 5:
            return 0
        return 1 if (api_scores[2] == 1 and api_scores[3] == 1 and api_scores[4] == 1) else 0

    def _query_ollama(self, prompt: str, temperature: Optional[float] = 0.0) -> str:
        payload = {
            "model": self.config.ollama_model,
            "prompt": prompt,
            "stream": False,
        }
        if temperature is not None:
            payload["options"] = {"temperature": temperature}

        response = requests.post(
            self.config.ollama_url,
            json=payload,
            timeout=self.config.ollama_timeout_s,
        )
        response.raise_for_status()
        return response.json().get("response", "").strip()

    def build_legal_prompt(self, footer_text: str) -> str:
        excerpt = footer_text[:2000] if footer_text else "No text"
        return (
            f"Analyze this website text:\n{excerpt}\n"
            "Does it explicitly mention:\n"
            "1. Privacy Policy\n"
            "2. GDPR or Cookie Consent\n"
            "3. Terms of Service\n"
            "4. Data Collection/Opt-out\n"
            "5. Data Transparency\n"
            "OUTPUT STRICTLY 5 DIGITS (0 or 1) separated by spaces. Example: 1 0 1 1 0.\n"
            "DO NOT WRITE ANYTHING ELSE."
        )

    def build_api_prompt(
        self,
        endpoint: str,
        error_404: str,
        error_400: str,
        error_500: str,
    ) -> str:
        return (
            f"Evaluate APIs: {endpoint}\n"
            f"Errors: 404: {error_404[:50]} | 400: {error_400[:50]} | 500: {error_500[:50]}\n"
            "Score (0 or 1) for:\n"
            "1. Semantic naming\n"
            "2. Modern Architecture\n"
            "3. Readable 404\n"
            "4. Readable 400\n"
            "5. Readable 500\n"
            "6. Error Safety\n"
            "OUTPUT STRICTLY 6 DIGITS (0 or 1). Example: 1 1 0 1 1 1. NO WORDS."
        )

    def build_summary_prompt(
        self,
        legal_scores: List[int],
        api_scores: List[int],
        error_handling_combined: int,
        bot_blocked: int,
        mobile_responsive: int,
    ) -> str:
        return (
            "You are a strict Auditor. Read these scores (1=Yes/Pass, 0=No/Fail):\n"
            f"Legal Scores: {legal_scores}\n"
            f"API Quality: {api_scores}\n"
            f"Error Handling Combined: {error_handling_combined}\n"
            f"Bot Detection Blocked Successfully: {bot_blocked}\n"
            f"Mobile Responsive: {mobile_responsive}\n"
            "Write a short, bulleted executive summary.\n"
            "RULES:\n"
            "1. DO NOT write any intro or outro.\n"
            "2. If Bot Detection is 1, it means PASS (the bot was successfully blocked).\n"
            "3. Follow this EXACT template, replace brackets with your analysis based ONLY on the numbers above:\n"
            "- Legal & Compliance: [Pass/Fail] - [Brief explanation]\n"
            "- API Quality & Errors: [Pass/Fail] - [Brief explanation]\n"
            "- Bot Security: [Pass/Fail] - [Brief explanation]\n"
            "- UI/UX & Mobile: [Pass/Fail] - [Brief explanation]"
        )

    def run(
        self,
        footer_text: str,
        endpoint: str,
        error_404: str,
        error_400: str,
        error_500: str,
        bot_blocked: int,
        mobile_responsive: int,
    ) -> SemanticAuditResult:
        """Execute all three sequential Ollama prompts (legal, API quality, executive summary)."""
        result = SemanticAuditResult()

        # Prompt 1: Legal & Compliance transparency
        try:
            raw_legal = self._query_ollama(self.build_legal_prompt(footer_text), temperature=0.0)
            result.raw_legal_output = raw_legal
            result.legal_scores = self.parse_binary_scores(raw_legal, expected_count=5)
        except Exception as exc:
            print(f"[!] Ollama Prompt 1 failed: {exc}", flush=True)

        # Prompt 2: API naming, architecture, and error clarity/safety
        try:
            raw_api = self._query_ollama(
                self.build_api_prompt(endpoint, error_404, error_400, error_500),
                temperature=0.0,
            )
            result.raw_api_output = raw_api
            result.api_scores = self.parse_binary_scores(raw_api, expected_count=6)
            result.error_handling_combined = self.combine_error_readability(result.api_scores)
        except Exception as exc:
            print(f"[!] Ollama Prompt 2 failed: {exc}", flush=True)

        # Prompt 3: Consolidated executive summary
        try:
            summary_prompt = self.build_summary_prompt(
                legal_scores=result.legal_scores,
                api_scores=result.api_scores,
                error_handling_combined=result.error_handling_combined,
                bot_blocked=bot_blocked,
                mobile_responsive=mobile_responsive,
            )
            result.executive_summary = self._query_ollama(summary_prompt, temperature=None)
        except Exception as exc:
            print(f"[!] Ollama Prompt 3 failed: {exc}", flush=True)
            result.executive_summary = "Audit summary unavailable (Ollama request failed)."

        return result

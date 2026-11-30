"""End-to-end AUREA auditing pipeline orchestrator."""

import time
from typing import Any, Dict

from .browser_auditor import BrowserAuditor
from .config import AuditConfig
from .deterministic import DeterministicValidator
from .reporter import AuditReporter
from .semantic_llm import SemanticAuditor


class AureaPipeline:
    """Coordinates Playwright acquisition, deterministic checks, local LLM reasoning, and reporting."""

    def __init__(self, config: AuditConfig) -> None:
        self.config = config
        self.browser_auditor = BrowserAuditor(config)
        self.deterministic_validator = DeterministicValidator(config)
        self.semantic_auditor = SemanticAuditor(config)
        self.reporter = AuditReporter(config)

    def run(self, send_measurify: bool = False) -> Dict[str, Any]:
        """Run the full 4-stage AUREA auditing workflow and return the structured report."""
        print("=" * 65)
        print(f"AUREA AUDITOR PIPELINE | Target: {self.config.normalized_target_url()}")
        print("=" * 65, flush=True)

        total_start = time.perf_counter()

        # Stage 1: Runtime Interaction & Data Acquisition (Playwright)
        print("\n[Stage 1/4] Playwright runtime interaction & data acquisition...", flush=True)
        t1_start = time.perf_counter()
        browser_res = self.browser_auditor.run()
        t1_elapsed = round(time.perf_counter() - t1_start, 2)

        # Stage 2: Deterministic Validation (Python rules)
        print("\n[Stage 2/4] Deterministic API & security validation...", flush=True)
        t2_start = time.perf_counter()
        det_res = self.deterministic_validator.run(browser_res.captured_apis)
        t2_elapsed = round(time.perf_counter() - t2_start, 2)

        # Stage 3: Semantic Reasoning (Local Llama 3 via Ollama)
        print("\n[Stage 3/4] Semantic reasoning via local Ollama LLM...", flush=True)
        t3_start = time.perf_counter()
        sem_res = self.semantic_auditor.run(
            footer_text=browser_res.footer_text,
            endpoint=det_res.tested_endpoint,
            error_404=det_res.error_404_text,
            error_400=det_res.error_400_text,
            error_500=det_res.error_500_text,
            bot_blocked=det_res.api_security_auth,
            mobile_responsive=browser_res.ui_mobile_responsive,
        )
        t3_elapsed = round(time.perf_counter() - t3_start, 2)

        # Stage 4: Result Aggregation & Reporting
        print("\n[Stage 4/4] Aggregating and saving audit report...", flush=True)
        t4_start = time.perf_counter()
        timings = {
            "stage_1_playwright": t1_elapsed,
            "stage_2_deterministic": t2_elapsed,
            "stage_3_semantic_llm": t3_elapsed,
            "stage_4_reporting": 0.0,
            "total": 0.0,
        }
        report = self.reporter.build_report(browser_res, det_res, sem_res, timings)
        report_path = self.reporter.save_local_json(report)

        measurify_status = None
        if send_measurify:
            measurify_status = self.reporter.send_to_measurify(report)

        t4_elapsed = round(time.perf_counter() - t4_start, 2)
        total_elapsed = round(time.perf_counter() - total_start, 2)
        report["stage_timings_seconds"]["stage_4_reporting"] = t4_elapsed
        report["stage_timings_seconds"]["total"] = total_elapsed

        # Re-save final JSON with completed Stage 4 & total timings
        with open(report_path, "w", encoding="utf-8") as f:
            import json
            json.dump(report, f, indent=2, ensure_ascii=False)

        self._print_execution_summary(report, report_path, measurify_status)
        return report

    @staticmethod
    def _print_execution_summary(
        report: Dict[str, Any],
        report_path: str,
        measurify_status: Any,
    ) -> None:
        t = report["stage_timings_seconds"]
        print("\n" + "=" * 55)
        print("AUREA EXECUTION TIME & SUMMARY REPORT")
        print("=" * 55)
        print(f"1. Playwright (Data Acquisition): {t['stage_1_playwright']:8.2f} s")
        print(f"2. Deterministic Validation:      {t['stage_2_deterministic']:8.2f} s")
        print(f"3. Semantic Reasoning (LLM):      {t['stage_3_semantic_llm']:8.2f} s")
        print(f"4. Integrated Reporting:          {t['stage_4_reporting']:8.2f} s")
        print("-" * 55)
        print(f"TOTAL TIME:                       {t['total']:8.2f} s")
        print(
            f"PASS RATE:                        {report['passed_checks']}/{report['total_boolean_checks']} "
            f"({report['pass_rate_percent']}%)"
        )
        print(f"LOCAL REPORT:                     {report_path}")
        if measurify_status is not None:
            print(f"MEASURIFY HTTP STATUS:            {measurify_status}")
        print("=" * 55 + "\n")

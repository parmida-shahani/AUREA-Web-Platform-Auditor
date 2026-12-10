"""Stages 6-7: Unified result aggregation, local JSON export, and optional Measurify streaming."""

from datetime import datetime, timezone
import http.client
import json
import os
import ssl
from typing import Any, Dict, List, Optional

from .browser_auditor import BrowserAuditResult
from .config import AuditConfig
from .deterministic import DeterministicAuditResult
from .semantic_llm import SemanticAuditResult


class AuditReporter:
    """Formats audit metrics into a unified report and streams optionally to Measurify."""

    def __init__(self, config: AuditConfig) -> None:
        self.config = config

    @staticmethod
    def build_measurify_values(
        browser_res: BrowserAuditResult,
        det_res: DeterministicAuditResult,
        sem_res: SemanticAuditResult,
    ) -> List[Any]:
        """Construct the 25-element Measurify time-series array matching the AUREA data model."""
        return [
            browser_res.website_status,
            browser_res.load_time_ms,
            browser_res.interactivity_ms,
            browser_res.js_enabled,
            browser_res.https_secured,
            sem_res.legal_scores[0],
            sem_res.legal_scores[1],
            sem_res.legal_scores[2],
            sem_res.legal_scores[3],
            sem_res.legal_scores[4],
            sem_res.api_scores[0],
            sem_res.api_scores[1],
            sem_res.error_handling_combined,
            det_res.api_security_auth,
            det_res.api_idempotency,
            det_res.response_time_ms,
            sem_res.api_scores[5],
            det_res.api_versioning,
            det_res.api_json_format,
            det_res.api_schema_valid,
            browser_res.ui_cross_browser,
            browser_res.ui_mobile_responsive,
            browser_res.security_safe_assets,
            browser_res.security_cookie_flags,
            str(sem_res.executive_summary),
        ]

    def build_report(
        self,
        browser_res: BrowserAuditResult,
        det_res: DeterministicAuditResult,
        sem_res: SemanticAuditResult,
        timings_s: Dict[str, float],
    ) -> Dict[str, Any]:
        """Build a structured, human-readable JSON report alongside the 25-value array."""
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        boolean_metrics = {
            "website_status": browser_res.website_status,
            "js_enabled": browser_res.js_enabled,
            "https_secured": browser_res.https_secured,
            "has_privacy_policy": sem_res.legal_scores[0],
            "complies_gdpr": sem_res.legal_scores[1],
            "rules_documented": sem_res.legal_scores[2],
            "data_collection_opt_out": sem_res.legal_scores[3],
            "data_transparency": sem_res.legal_scores[4],
            "api_semantic_naming": sem_res.api_scores[0],
            "api_restful_standard": sem_res.api_scores[1],
            "api_error_handling": sem_res.error_handling_combined,
            "bot_testing": det_res.api_security_auth,
            "api_idempotency": det_res.api_idempotency,
            "meaningful_errors": sem_res.api_scores[5],
            "api_versioning": det_res.api_versioning,
            "api_json_format": det_res.api_json_format,
            "api_schema_valid": det_res.api_schema_valid,
            "ui_cross_browser": browser_res.ui_cross_browser,
            "ui_mobile_responsive": browser_res.ui_mobile_responsive,
            "security_safe_assets": browser_res.security_safe_assets,
            "security_cookie_flags": browser_res.security_cookie_flags,
        }

        passed = sum(boolean_metrics.values())
        total = len(boolean_metrics)

        return {
            "timestamp": timestamp,
            "target_url": self.config.normalized_target_url(),
            "final_url": browser_res.final_url,
            "tested_api_endpoint": det_res.tested_endpoint,
            "pass_rate_percent": round((passed / total) * 100, 1),
            "passed_checks": passed,
            "total_boolean_checks": total,
            "quantitative_metrics": {
                "load_time_ms": browser_res.load_time_ms,
                "interactivity_ms": browser_res.interactivity_ms,
                "api_response_time_ms": det_res.response_time_ms,
                "bot_status_code": det_res.bot_status_code,
            },
            "boolean_metrics": boolean_metrics,
            "diagnostics": {
                "page_errors": browser_res.page_errors,
                "cross_browser": browser_res.cross_browser_details,
                "stage_errors": browser_res.stage_errors,
            },
            "executive_summary": sem_res.executive_summary,
            "stage_timings_seconds": timings_s,
            "measurify_values_array": self.build_measurify_values(browser_res, det_res, sem_res),
        }

    def save_local_json(self, report: Dict[str, Any]) -> str:
        """Persist the structured audit report locally as JSON."""
        os.makedirs(self.config.output_dir, exist_ok=True)
        safe_ts = report["timestamp"].replace(":", "-").replace(".", "-")
        filepath = os.path.join(self.config.output_dir, f"aurea_report_{safe_ts}.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        return filepath

    def send_to_measurify(self, report: Dict[str, Any]) -> Optional[int]:
        """Stream the 25-value payload to a Measurify REST API instance if configured."""
        if not all(
            [
                self.config.measurify_domain,
                self.config.measurify_measurement_id,
                self.config.measurify_device_id,
                self.config.measurify_token,
            ]
        ):
            return None

        payload = {
            "timestamp": report["timestamp"],
            "device": self.config.measurify_device_id,
            "values": report["measurify_values_array"],
        }
        ctx = (
            ssl.create_default_context()
            if self.config.verify_ssl
            else ssl._create_unverified_context()
        )
        conn = http.client.HTTPSConnection(self.config.measurify_domain, context=ctx)
        conn.request(
            "POST",
            f"/v1/measurements/{self.config.measurify_measurement_id}/timeserie",
            json.dumps(payload),
            {
                "Content-Type": "application/json",
                "Authorization": self.config.measurify_token,
            },
        )
        resp = conn.getresponse()
        status = resp.status
        conn.close()
        return status

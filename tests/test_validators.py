"""Unit tests for deterministic rules, cookie checks, and LLM output parsing."""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from aurea.browser_auditor import BrowserAuditor
from aurea.deterministic import DeterministicValidator
from aurea.semantic_llm import SemanticAuditor


def test_select_target_endpoint_skips_analytics():
    captured = [
        "https://example.com/analytics/collect",
        "https://example.com/telemetry/event",
        "https://example.com/api/v1/metrics",
    ]
    selected = DeterministicValidator.select_target_endpoint(captured, "https://example.com/")
    assert selected == "https://example.com/api/v1/metrics"


def test_select_target_endpoint_fallback_when_empty():
    selected = DeterministicValidator.select_target_endpoint([], "https://example.com/")
    assert selected == "https://example.com/api/v1/test"


def test_api_versioning_detection():
    assert DeterministicValidator.has_api_versioning("https://example.com/api/v1/users") == 1
    assert DeterministicValidator.has_api_versioning("https://example.com/api/v12/status") == 1
    assert DeterministicValidator.has_api_versioning("https://example.com/api/users") == 0


def test_bot_blocking_logic():
    assert DeterministicValidator.is_bot_blocked(403, "Forbidden") == 1
    assert DeterministicValidator.is_bot_blocked(429, "Too Many Requests") == 1
    assert DeterministicValidator.is_bot_blocked(200, "Blocked") == 1
    assert DeterministicValidator.is_bot_blocked(200, "x" * 1500) == 0


def test_cookie_flag_evaluation():
    secure_cookies = [
        {"name": "sid", "httpOnly": True, "secure": True},
        {"name": "prefs", "httpOnly": False, "secure": True},
    ]
    insecure_cookies = [
        {"name": "sid", "httpOnly": True, "secure": True},
        {"name": "unsafe", "httpOnly": False, "secure": False},
    ]
    assert BrowserAuditor.evaluate_cookie_flags(secure_cookies) == 1
    assert BrowserAuditor.evaluate_cookie_flags(insecure_cookies) == 0
    assert BrowserAuditor.evaluate_cookie_flags([]) == 0


def test_parse_binary_scores_clean_and_fallback():
    assert SemanticAuditor.parse_binary_scores("1 0 1 1 0", 5) == [1, 0, 1, 1, 0]
    assert SemanticAuditor.parse_binary_scores("Scores: 1 1", 5) == [1, 1, 0, 0, 0]
    assert SemanticAuditor.parse_binary_scores("invalid output", 3) == [0, 0, 0]


def test_combine_error_readability():
    assert SemanticAuditor.combine_error_readability([1, 1, 1, 1, 1, 1]) == 1
    assert SemanticAuditor.combine_error_readability([1, 1, 1, 0, 1, 1]) == 0


def test_https_uses_final_resolved_url():
    assert BrowserAuditor.evaluate_https("https://example.com/") == 1
    assert BrowserAuditor.evaluate_https("http://example.com/") == 0
    assert BrowserAuditor.evaluate_https("") == 0


def test_safe_assets_detects_mixed_content():
    page = "https://example.com/"
    clean = ["https://example.com/app.js", "https://cdn.example.com/style.css"]
    mixed = clean + ["http://tracker.example.net/pixel.gif"]
    assert BrowserAuditor.evaluate_safe_assets(page, clean) == 1
    assert BrowserAuditor.evaluate_safe_assets(page, mixed) == 0
    assert BrowserAuditor.evaluate_safe_assets("http://example.com/", clean) == 0


def test_js_health_requires_execution_and_no_errors():
    assert BrowserAuditor.evaluate_js_health(True, []) == 1
    assert BrowserAuditor.evaluate_js_health(True, ["TypeError: x is undefined"]) == 0
    assert BrowserAuditor.evaluate_js_health(False, []) == 0


def test_cross_browser_requires_every_engine():
    assert BrowserAuditor.evaluate_cross_browser({"firefox": "ok", "webkit": "ok"}) == 1
    assert BrowserAuditor.evaluate_cross_browser({"firefox": "ok", "webkit": "failed (status 403)"}) == 0
    assert BrowserAuditor.evaluate_cross_browser({}) == 0

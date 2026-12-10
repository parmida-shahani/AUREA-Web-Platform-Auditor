"""Stage 1: Dynamic browser interaction and runtime data acquisition via Playwright."""

from dataclasses import dataclass, field
import time
from typing import Any, Dict, List

from .config import AuditConfig


OVERLAY_CLEANUP_JS = """
() => {
    const selectors = [
        '[class*="cookie"]',
        '[id*="cookie"]',
        '[class*="banner"]',
        '[class*="modal"]',
        '[class*="consent"]'
    ];
    let removed = 0;
    document.querySelectorAll(selectors.join(',')).forEach(el => {
        const style = window.getComputedStyle(el);
        if (
            style.position === 'fixed' ||
            style.position === 'absolute' ||
            parseInt(style.zIndex || '0', 10) > 100
        ) {
            el.remove();
            removed++;
        }
    });
    return removed;
}
"""


@dataclass
class BrowserAuditResult:
    """Artifacts and checks collected during the Playwright runtime session."""

    captured_apis: List[str] = field(default_factory=list)
    captured_responses: List[Dict[str, Any]] = field(default_factory=list)
    footer_text: str = ""
    ux_404_text: str = ""
    load_time_ms: int = 0
    interactivity_ms: int = 0
    security_cookie_flags: int = 0
    ui_mobile_responsive: int = 0
    ui_cross_browser: int = 0
    security_safe_assets: int = 0
    website_status: int = 0
    js_enabled: int = 0
    https_secured: int = 0
    final_url: str = ""
    page_errors: List[str] = field(default_factory=list)
    cross_browser_details: Dict[str, str] = field(default_factory=dict)
    stage_errors: List[str] = field(default_factory=list)


class BrowserAuditor:
    """Drives Chromium via Playwright to collect DOM, network, cookie, and viewport artifacts."""

    def __init__(self, config: AuditConfig) -> None:
        self.config = config

    @staticmethod
    def evaluate_cookie_flags(cookies: List[Dict[str, Any]], sample_size: int = 3) -> int:
        """Return 1 if sampled cookies exist and each enforces HttpOnly or Secure."""
        if not cookies:
            return 0
        sampled = cookies[:sample_size]
        return 1 if all(c.get("httpOnly", False) or c.get("secure", False) for c in sampled) else 0

    @staticmethod
    def evaluate_https(final_url: str) -> int:
        """Return 1 if the page finally resolved (after redirects) to an HTTPS URL."""
        return 1 if (final_url or "").lower().startswith("https://") else 0

    @staticmethod
    def evaluate_safe_assets(final_url: str, response_urls: List[str]) -> int:
        """Return 1 if an HTTPS page loaded no sub-resources over plain HTTP (no mixed content)."""
        if not BrowserAuditor.evaluate_https(final_url):
            return 0
        return 0 if any(u.lower().startswith("http://") for u in response_urls) else 1

    @staticmethod
    def evaluate_js_health(js_executed: bool, page_errors: List[str]) -> int:
        """Return 1 if JavaScript ran on the page and raised no uncaught exceptions."""
        return 1 if js_executed and not page_errors else 0

    @staticmethod
    def evaluate_cross_browser(results: Dict[str, str]) -> int:
        """Return 1 only if every extra engine loaded the page successfully ("ok")."""
        return 1 if results and all(v == "ok" for v in results.values()) else 0

    def _check_other_engines(self, p: Any, target_url: str) -> Dict[str, str]:
        """Load the page headless in Firefox and WebKit and report 'ok' or the failure reason."""
        details: Dict[str, str] = {}
        for name in self.config.cross_browser_engines:
            try:
                engine = getattr(p, name)
                b = engine.launch(headless=True)
                try:
                    pg = b.new_page()
                    resp = pg.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                    text_len = len(pg.evaluate("() => (document.body && document.body.innerText) || ''"))
                    if resp is not None and resp.status < 400 and text_len > 0:
                        details[name] = "ok"
                    else:
                        status = resp.status if resp is not None else "no response"
                        details[name] = f"failed (status {status}, {text_len} chars of text)"
                finally:
                    b.close()
            except Exception as exc:  # browser not installed, timeout, crash
                details[name] = f"error: {str(exc).splitlines()[0][:120]}"
        return details

    def run(self) -> BrowserAuditResult:
        """Execute Stage 1 runtime inspection in a single Playwright session."""
        from playwright.sync_api import sync_playwright

        result = BrowserAuditResult()
        target_url = self.config.normalized_target_url()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.config.headless)
            context = browser.new_context(user_agent=self.config.user_agent)
            page = context.new_page()

            # Step 0: Intercept XHR and Fetch background API traffic
            def on_request(request: Any) -> None:
                if request.resource_type in ("xhr", "fetch"):
                    result.captured_apis.append(request.url)

            def on_response(response: Any) -> None:
                result.captured_responses.append(
                    {
                        "url": response.url,
                        "status": response.status,
                        "headers": dict(response.headers),
                    }
                )

            page.on("request", on_request)
            page.on("response", on_response)
            page.on("pageerror", lambda err: result.page_errors.append(str(err)[:200]))

            # Step 1: Navigate to target platform
            start_nav = time.time()
            response = page.goto(
                target_url,
                wait_until="domcontentloaded",
                timeout=self.config.navigation_timeout_ms,
            )
            if response is not None:
                result.website_status = 1 if 200 <= response.status < 400 else 0
            result.final_url = page.url
            result.https_secured = self.evaluate_https(page.url)

            # Optional human-in-the-loop window (CAPTCHA, consent overlays, dynamic UI)
            if self.config.manual_wait_ms > 0:
                print(
                    f"[*] Waiting {self.config.manual_wait_ms / 1000:.0f}s for manual interaction...",
                    flush=True,
                )
                page.wait_for_timeout(self.config.manual_wait_ms)

            # Clean residual modal/consent overlays before text extraction
            try:
                page.evaluate(OVERLAY_CLEANUP_JS)
            except Exception:
                pass

            # Scroll to bottom to expose footer and lazy-loaded elements
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(2000)

            result.load_time_ms = round((time.time() - start_nav) * 1000)

            try:
                interactivity = page.evaluate(
                    """() => {
                        const nav = performance.getEntriesByType('navigation')[0];
                        if (nav && nav.domContentLoadedEventEnd) {
                            return Math.round(nav.domContentLoadedEventEnd);
                        }
                        const t = window.performance.timing;
                        return Math.max(0, t.domContentLoadedEventEnd - t.navigationStart);
                    }"""
                )
                result.interactivity_ms = int(interactivity or 0)
            except Exception:
                result.interactivity_ms = 0

            # Extract trailing 4000 characters (typically containing legal links & footer)
            try:
                result.footer_text = page.evaluate(
                    """() => {
                        const bodyText = document.body.innerText || '';
                        return bodyText.length > 4000 ? bodyText.slice(-4000) : bodyText;
                    }"""
                )
            except Exception:
                result.footer_text = ""

            # JavaScript health: did scripts run, and without uncaught exceptions?
            try:
                js_executed = bool(page.evaluate("() => document.scripts.length > 0"))
            except Exception as exc:
                js_executed = False
                result.stage_errors.append(f"js check: {exc}")
            result.js_enabled = self.evaluate_js_health(js_executed, result.page_errors)

            # Mixed content: every sub-resource of an HTTPS page must also be HTTPS
            result.security_safe_assets = self.evaluate_safe_assets(
                result.final_url, [r["url"] for r in result.captured_responses]
            )

            # Check fallback 404 page
            try:
                page.goto(
                    target_url + "invalid_test_404_page_xyz",
                    wait_until="domcontentloaded",
                    timeout=5000,
                )
                result.ux_404_text = page.evaluate("() => document.body.innerText").strip()
            except Exception:
                result.ux_404_text = "404 page unavailable"

            # Step 1.5: Session cookie flags
            try:
                cookies = context.cookies()
                result.security_cookie_flags = self.evaluate_cookie_flags(cookies)
            except Exception:
                result.security_cookie_flags = 0

            # Mobile viewport check (375x812 context)
            try:
                mobile_context = browser.new_context(viewport={"width": 375, "height": 812})
                mobile_page = mobile_context.new_page()
                mobile_page.goto(target_url, wait_until="domcontentloaded", timeout=15000)
                viewport_valid = mobile_page.evaluate(
                    """() => {
                        const vp = document.querySelector('meta[name="viewport"]');
                        return Boolean(vp && vp.content && vp.content.includes('width=device-width'));
                    }"""
                )
                result.ui_mobile_responsive = 1 if viewport_valid else 0
                mobile_page.close()
                mobile_context.close()
            except Exception:
                result.ui_mobile_responsive = 0

            browser.close()

            # Cross-browser: the same page must load in Firefox and WebKit too
            if self.config.cross_browser:
                result.cross_browser_details = self._check_other_engines(p, target_url)
                result.ui_cross_browser = self.evaluate_cross_browser(result.cross_browser_details)
            else:
                result.cross_browser_details = {"skipped": "run with --cross-browser"}
                result.ui_cross_browser = 0

        return result

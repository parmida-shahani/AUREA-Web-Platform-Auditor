"""Command-line entry point for the AUREA Web Platform Auditor."""

import argparse
import io
import sys

# Ensure UTF-8 output on Windows consoles
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

sys.path.insert(0, "src")

from aurea import AuditConfig, AureaPipeline


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AUREA: An LLM-Augmented Web Platform Auditing Framework"
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Target website URL to audit (e.g. https://www.pagopa.gov.it/)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chromium in headless mode instead of a visible window",
    )
    parser.add_argument(
        "--wait",
        type=int,
        default=15,
        help="Human-in-the-loop pause in seconds after initial page load (default: 15)",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Local Ollama model name (default: llama3)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="reports",
        help="Directory where JSON audit reports are saved (default: reports)",
    )
    parser.add_argument(
        "--send-measurify",
        action="store_true",
        help="Also stream results to Measurify REST API using .env credentials",
    )
    parser.add_argument(
        "--no-cross-browser",
        action="store_true",
        help="Skip the Firefox/WebKit load check (the cross-browser indicator is then reported as 0)",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable TLS certificate verification during local testing",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = AuditConfig()

    if args.url:
        config.target_url = args.url
    if args.headless:
        config.headless = True
    if args.wait is not None:
        config.manual_wait_ms = max(0, args.wait) * 1000
    if args.model:
        config.ollama_model = args.model
    if args.output_dir:
        config.output_dir = args.output_dir
    if args.no_cross_browser:
        config.cross_browser = False
    if args.insecure:
        config.verify_ssl = False

    pipeline = AureaPipeline(config)
    pipeline.run(send_measurify=args.send_measurify)


if __name__ == "__main__":
    main()

# AUREA: An LLM-Augmented Web Platform Auditing Framework

**AUREA (Automated Unified Runtime Auditor)** is a modular, object-oriented Python framework for unified runtime auditing of web platforms across **usability, security, interoperability, and legal compliance**.

Instead of stitching together disconnected tools, AUREA combines three layers in a single execution session:
1. **Dynamic Browser Automation (Playwright):** Renders modern Single Page Applications (SPAs), intercepts background XHR/Fetch API traffic, inspects session cookies, validates mobile viewport responsiveness, and supports human-in-the-loop interaction (e.g., CAPTCHAs and consent banners).
2. **Deterministic Validation (Python):** Executes fast, exact rule-based checks for measurable criteria such as mobile responsiveness (`width=device-width`), `HttpOnly`/`Secure` cookie flags, API JSON formatting and schema validity, idempotency, URI versioning, and basic bot protection (`BadBot/1.0`).
3. **Local Semantic Reasoning (Llama 3 via Ollama):** Evaluates contextual aspects that fixed rules cannot handle reliably—such as GDPR transparency, privacy policy mentions, API semantic naming, and error-message clarity/safety—strictly locally so sensitive runtime payloads never leave the machine.

Published and presented at **IEEE SEEDA-CECNSM 2026** (*11th South-East Europe Design Automation, Computer Engineering, Computer Networks and Social Media Conference*).

---

## Architecture Overview

```text
Target Web Platform
        │
        ▼
┌─────────────────────────────────────────┐
│ 1. Runtime Interaction & Acquisition    │  Playwright (Chromium)
│    DOM, XHR/Fetch APIs, Cookies, Mobile │
└───────────────────┬─────────────────────┘
                    ▼
┌─────────────────────────────────────────┐
│ 2. Deterministic Validation             │  Python Rules (requests, regex)
│    JSON, Schema, Idempotency, Bot Test  │
└───────────────────┬─────────────────────┘
                    ▼
┌─────────────────────────────────────────┐
│ 3. Local Semantic Reasoning             │  Ollama (Llama 3, temp=0.0)
│    GDPR/Legal Text, API Error Clarity   │
└───────────────────┬─────────────────────┘
                    ▼
┌─────────────────────────────────────────┐
│ 4. Unified Reporting & Visualization    │  Local JSON + Optional Measurify API
│    21 Boolean Indicators + Summary      │
└─────────────────────────────────────────┘
```

---

## Experimental Evaluation (Pilot Study)

AUREA was evaluated across **25 automated runs** each on two live production platforms with distinct architectures—**PagoPA** (Italian public-administration payment platform) and **Just Eat UK** (commercial SPA)—without site-specific code modifications.

### Execution Time Profiling (Intel Core i3, 8 GB RAM, CPU-only local LLM)

| Pipeline Stage | PagoPA (s) | Just Eat UK (s) |
| :--- | :---: | :---: |
| Stage 1: Playwright Data Acquisition | 37.30 | 24.66 |
| Stage 2: Deterministic Validation | 0.83 | 0.69 |
| Stage 3: Semantic Reasoning (Llama 3) | 564.08 | 412.31 |
| Stage 4: Integrated Reporting | 0.24 | 0.21 |
| **Total Execution Time** | **602.45** | **437.88** |

* **Key Findings:** Deterministic checks take under 1 second, while local CPU LLM inference accounts for ~93% of total execution time—demonstrating why separating deterministic assertions from LLM reasoning is essential in practical QA pipelines.
* **Human-Expert Agreement:** In a targeted manual validation sample of 15 semantic evaluations (legal transparency and API error-handling checks), AUREA achieved **93% agreement** with independent human expert labeling.
* **Dashboard Pass Rates:** PagoPA achieved **71%** overall (15/21 Boolean indicators; max API response time 457 ms) and Just Eat UK achieved **67%** overall (14/21 Boolean indicators; max API response time 742 ms).

---

## Repository Structure

```text
AUREA-Web-Platform-Auditor/
├── src/
│   └── aurea/
│       ├── config.py             # Environment & runtime configuration
│       ├── browser_auditor.py    # Stage 1: Playwright DOM, API, cookie & viewport capture
│       ├── deterministic.py      # Stage 2: Rule-based API, JSON, idempotency & bot checks
│       ├── semantic_llm.py       # Stage 3: Local Ollama (Llama 3) prompts & strict parsing
│       ├── reporter.py           # Stage 4: Local JSON report & optional Measurify REST API
│       └── pipeline.py           # End-to-end pipeline orchestration & timing profiler
├── tests/
│   └── test_validators.py        # Pytest unit tests for deterministic rules & LLM parsing
├── main.py                       # CLI entry point
├── requirements.txt
├── .env.example
└── LICENSE
```

---

## Quick Start

### Prerequisites
* Python 3.10+
* [Ollama](https://ollama.com/) installed locally with the `llama3` model pulled:
  ```bash
  ollama pull llama3
  ```

### Installation
```bash
git clone https://github.com/parmida-shahani/AUREA-Web-Platform-Auditor.git
cd AUREA-Web-Platform-Auditor

python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

### Configuration (Optional)
Copy `.env.example` to `.env` if you want to customize defaults or enable optional streaming to a Measurify REST API server:
```bash
cp .env.example .env
```

### Running an Audit
```bash
# Run with visible Chromium window (supports 15s human-in-the-loop window)
python main.py --url https://www.pagopa.gov.it/

# Run headless without manual pause
python main.py --url https://www.pagopa.gov.it/ --headless --wait 0
```
Each run generates a structured JSON report under `reports/` containing all 21 Boolean indicators, quantitative timings, stage profiling, and the LLM-generated executive summary.

### Running Unit Tests
```bash
pytest -v
```

---

## Citation

If you reference or build upon AUREA, please cite the IEEE SEEDA-CECNSM 2026 paper:

```bibtex
@inproceedings{shahani2026aurea,
  author    = {Shahani, Parmida and Fresta, Matteo and Berta, Riccardo and Rojhan, Hadise and Lazzaroni, Luca and Bellotti, Francesco and Pighetti, Alessandro},
  title     = {AUREA: an LLM-Augmented Web Platform Auditing Framework},
  booktitle = {2026 11th South-East Europe Design Automation, Computer Engineering, Computer Networks and Social Media Conference (SEEDA-CECNSM)},
  year      = {2026},
  publisher = {IEEE}
}
```

# Chat Unread Agent

Desktop unread-message scanning agent for a chat/recruiting workflow. It locates
the target desktop window, screenshots configured regions, detects unread badges,
OCRs conversation text, extracts candidate fields, stores the result in SQLite,
and renders a small Streamlit dashboard.

## Architecture

```mermaid
flowchart LR
    Config["config/settings + regions.yaml"] --> Runner["orchestrator"]
    Capture["capture/window + screenshot"] --> Runner
    Detector["detector/unread + badge_count"] --> Runner
    Automation["automation/actions"] --> Runner
    OCR["ocr/reader"] --> Runner
    AI["ai/client + extractor"] --> Runner
    Runner --> Storage["storage/SQLite repositories"]
    Storage --> Web["web/Streamlit dashboard"]
    Storage --> CLI["scripts/run_scan.py"]
```

## Repository Layout

```text
.
|-- config/
|   `-- regions.yaml
|-- docs/
|-- scripts/
|   |-- calibrate.py
|   `-- run_scan.py
|-- src/
|   |-- ai/
|   |-- automation/
|   |-- capture/
|   |-- config/
|   |-- detector/
|   |-- models/
|   |-- observability/
|   |-- ocr/
|   |-- orchestrator/
|   |-- storage/
|   `-- web/
|-- tests/
|-- .env.example
|-- PRD.md
|-- README.md
|-- requirements.txt
`-- TDD.md
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -c "import src"
```

Edit `.env`:

```dotenv
WINDOW_TITLE=Your Chat Window Title
REGIONS_PATH=config/regions.yaml
DATABASE_URL=sqlite:///data/chat_unread.db
SCROLL_PAGES=3
LLM_API_KEY=optional-claude-key
```

`LLM_API_KEY` enables LLM-assisted extraction. Without it, candidate extraction
uses deterministic rules only.

## Region Calibration

Create or update `config/regions.yaml` from a full-window screenshot:

```powershell
python scripts/calibrate.py --image path\to\screenshot.png --output config\regions.yaml
```

Select the regions in this order:

1. `list_area`: conversation list used for unread detection.
2. `chat_area`: message area used for OCR.
3. `card_area`: profile/card area used for candidate extraction.

The saved YAML uses this shape:

```yaml
list_area:
  description: Chat session list area used by detector.
  bbox: [0, 0, 320, 900]
chat_area:
  description: Active conversation message area used by OCR.
  bbox: [320, 0, 960, 900]
card_area:
  description: Candidate/message card area used by extractor.
  bbox: [360, 120, 880, 640]
```

`bbox` means `[x, y, width, height]` relative to the located application window.

## Run One Scan

Start the target desktop application, make sure the configured window title is
visible, then run:

```powershell
python scripts/run_scan.py
```

Useful overrides:

```powershell
python scripts/run_scan.py --window-title "BOSS" --regions-path config\regions.yaml
python scripts/run_scan.py --database-url sqlite:///data/demo.db --json
python scripts/run_scan.py --scroll-pages 1 --render-wait-ms 500
```

Example output:

```text
Scan complete
  scan_id: 12
  total: 8
  succeeded: 7
  failed: 1
```

## Web Dashboard

Run the Streamlit dashboard:

```powershell
python -m streamlit run src/web/app.py --server.address 127.0.0.1 --server.port 8501
```

Open `http://127.0.0.1:8501`.

The dashboard shows unread conversation stats, a conversation list, a start-scan
button, and a detail view with OCR messages, summary text, candidate fields, and
raw OCR text.

## Demo Flow

1. Install dependencies and create `.env`.
2. Capture a full screenshot of the target chat window.
3. Run `scripts/calibrate.py` and save `config/regions.yaml`.
4. Run `python scripts/run_scan.py --json`.
5. Open the Streamlit dashboard to inspect saved conversations.

## Compliance Boundaries

- Use only on accounts, windows, and data you are authorized to operate.
- The automation layer can click and scroll the target window. Keep the mouse and
  keyboard free while a scan is running.
- Do not use the agent to bypass platform rules, rate limits, access controls, or
  consent requirements.
- Treat OCR output, candidate data, phone numbers, and emails as personal data.
  Store only what is necessary and remove data when it is no longer needed.
- LLM extraction may send OCR text to the configured provider. Leave
  `LLM_API_KEY` unset when data must stay local.
- Validate generated summaries and extracted candidate fields before taking any
  business action.

## Development

```powershell
python -m pytest -q
python -m py_compile scripts\run_scan.py scripts\calibrate.py
```

Current implementation notes:

- `src/ai/summarizer.py` is still a placeholder; the CLI and web app use a local
  fallback summarizer.
- OCR uses lazy PaddleOCR initialization, so the first real scan can take longer
  than later scans.

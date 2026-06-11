param(
    [int]$Port = 8501,
    [switch]$SeedDemoData
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

python scripts/init_db.py

if ($SeedDemoData) {
    python scripts/seed_demo_data.py
}

python -m streamlit run src/web/streamlit_app.py --server.port $Port --server.headless true


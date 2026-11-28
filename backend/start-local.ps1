param(
    [string]$DecisionUrl = "",
    [int]$Port = 8000
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:NEXUS_GENERATOR_URL = "http://localhost:11434/api/generate"
if ($DecisionUrl) {
    $env:NEXUS_DECISION_URL = $DecisionUrl
}
python -m uvicorn app.main:app --port $Port

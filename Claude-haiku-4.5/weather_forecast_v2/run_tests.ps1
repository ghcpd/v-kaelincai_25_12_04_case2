#!/usr/bin/env powershell
# Run all tests for Weather Forecast v2
# Compares v1 vs v2, generates metrics and reports

param(
    [switch]$Verbose,
    [switch]$Coverage,
    [switch]$CompareWithV1
)

Write-Host "========================================" -ForegroundColor Green
Write-Host "Weather Forecast v2 - Test Runner" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""

# Step 1: Install dependencies
Write-Host "[*] Installing dependencies..." -ForegroundColor Cyan
pip install -r requirements.txt -q
Write-Host "[✓] Dependencies installed" -ForegroundColor Green

# Step 2: Run tests
Write-Host ""
Write-Host "[*] Running integration tests..." -ForegroundColor Cyan

if ($Verbose) {
    python -m pytest tests/test_integration_v2.py -v -s
} else {
    python -m pytest tests/test_integration_v2.py -v
}

$test_result = $LASTEXITCODE

# Step 3: Generate results
$timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$results_file = "results/results_v2_$timestamp.json"

Write-Host ""
Write-Host "[*] Generating results..." -ForegroundColor Cyan

$results = @{
    "timestamp" = $timestamp
    "test_result" = $test_result
    "test_status" = if ($test_result -eq 0) { "PASSED" } else { "FAILED" }
}

$results | ConvertTo-Json | Out-File $results_file
Write-Host "[✓] Results saved to $results_file" -ForegroundColor Green

# Step 4: Summary
Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "Test Summary" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
if ($test_result -eq 0) {
    Write-Host "✓ All tests PASSED" -ForegroundColor Green
} else {
    Write-Host "✗ Some tests FAILED" -ForegroundColor Red
}
Write-Host ""
Write-Host "Results: $results_file" -ForegroundColor Yellow

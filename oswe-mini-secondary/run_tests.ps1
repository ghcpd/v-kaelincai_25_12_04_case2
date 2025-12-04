Write-Host "Running v2 PoC tests (pytest)"
python -m pytest -q tests/ | Out-File -FilePath results_post.txt -Encoding utf8
Write-Host "Tests finished, results in results_post.txt"

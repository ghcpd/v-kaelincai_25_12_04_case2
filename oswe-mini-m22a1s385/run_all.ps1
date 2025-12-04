# Run legacy and v2 tests and capture outputs
New-Item -ItemType Directory -Force -Path results | Out-Null
pytest ..\issue_project\tests -q --disable-warnings --maxfail=1 *> results\results_pre.txt
pytest -q --disable-warnings --maxfail=1 *> results\results_post.txt
$pre = Get-Content results\results_pre.txt -Raw
$post = Get-Content results\results_post.txt -Raw
$agg = @{pre = $pre.Substring(0,[math]::Min($pre.Length,2000)); post = $post.Substring(0,[math]::Min($post.Length,2000))}
$agg | ConvertTo-Json | Set-Content results\aggregated_metrics.json
Write-Host 'Wrote results\aggregated_metrics.json'

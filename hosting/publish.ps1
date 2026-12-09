# Run this from a normal PowerShell terminal after GitHub authentication succeeds.
$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path (Join-Path $PSScriptRoot ".."))
gh auth status
if ($LASTEXITCODE -ne 0) { throw "Sign in with gh auth login -h github.com first" }

$files = @(
    ".gitignore",
    ".github/workflows/pages.yml",
    "README.md",
    "analysis/run_analysis.py",
    "analysis/funding_results.py",
    "data/audit/funding_paired_change.json",
    "data/audit/funding_panel_summary.csv",
    "docs/decisions.md",
    "docs/final_report_draft.md",
    "hosting/build_static.py",
    "hosting/verify_static.mjs",
    "hosting/publish.ps1",
    "web/app.js",
    "web/index.html",
    "web/static_api.js",
    "output/figures/funding_matched_panel_nominal.png",
    "output/final_submission/Final_Report.pdf",
    "output/final_submission/Project_Files.zip",
    "output/pdf/final_2026-12-08/Final_Report_Draft.pdf"
)
git add -- $files
if ($LASTEXITCODE -ne 0) { throw "git add failed" }
git commit -m "Publish static dashboard and strengthen final report"
if ($LASTEXITCODE -ne 0) { throw "git commit failed" }
git push origin main
if ($LASTEXITCODE -ne 0) { throw "git push failed" }

# A custom workflow is the Pages publishing source, including for an existing site.
$pagesExists = $false
try {
    gh api repos/ahmadiabubaker/nj-school-funding-observatory/pages --silent 2>$null
    $pagesExists = $LASTEXITCODE -eq 0
} catch {
    $pagesExists = $false
}
if ($pagesExists) {
    gh api -X PUT repos/ahmadiabubaker/nj-school-funding-observatory/pages -f build_type=workflow --silent
} else {
    gh api -X POST repos/ahmadiabubaker/nj-school-funding-observatory/pages -f build_type=workflow --silent
}
if ($LASTEXITCODE -ne 0) { throw "Could not configure GitHub Pages; use Settings > Pages" }
gh workflow run pages.yml --ref main
if ($LASTEXITCODE -ne 0) { throw "Could not start the Pages workflow" }
Write-Host "Publishing started. Check the Publish dashboard workflow, then verify the public URL."

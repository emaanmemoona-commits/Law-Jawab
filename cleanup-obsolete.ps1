# Removes files made obsolete by the Law-Jawab repair (run once from the project folder):
#   powershell -ExecutionPolicy Bypass -File cleanup-obsolete.ps1
# The listed files were emptied by the repair, so the project already works if you skip this.
$root = $PSScriptRoot
$obsolete = @(
  "backend\app\api\stubs.py",                    # Day-1 stubs returning fabricated laws/judgments (replaced by real routers)
  "backend\app\api\session.py",                  # logout moved into app\api\auth.py (now revokes the token)
  "scripts\day1_prototype.py",                   # prototype with hard-coded URLs and questions
  "backend\tests\test_api_ai_endpoints.py",      # tested the stub endpoints; replaced by test_workflows.py / test_rag_answers.py
  "backend\tests\test_document_analyzer.py",     # replaced by test_api_security.py / test_workflows.py (DB-backed documents)
  "backend\tests\test_library_and_workspaces.py",# replaced by test_library_and_corpus.py
  "backend\lawjawab.db",                         # old lite-mode database (old schema); start.ps1 now creates lawjawab_lite.db
  "frontend\tsconfig.tsbuildinfo"                # stale TypeScript build cache
)
foreach ($f in $obsolete) {
  $p = Join-Path $root $f
  if (Test-Path $p) { Remove-Item $p -Force; Write-Host "removed $f" } else { Write-Host "already gone: $f" }
}

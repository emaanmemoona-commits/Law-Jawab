# Downloads the decorative photographs used by the website into frontend\public\theme.
# Safe to run any time: files that already exist are skipped, and any download that fails is simply left
# out (the website only shows images that are present and falls back to textures otherwise).
$ErrorActionPreference = "Continue"
$dir = Join-Path $PSScriptRoot "frontend\public\theme"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$ua = "LawJawab/1.0 (local install; theme images)"

# 1) Figma theme exports (links may expire; the project already ships copies of these)
$figma = "https://www.figma.com/api/mcp/asset"
$files = @{
  "marble.jpg"   = "$figma/1aa651f1-e997-40f3-81f6-99ba22a880f2"
  "justitia.jpg" = "$figma/de7b4484-dbe1-41b3-9bcb-14d553da842c"
  "walnut.jpg"   = "$figma/56769d0b-a561-41b5-8b1a-b6728f4f3775"
  "court.jpg"    = "$figma/8903d90e-2593-4ac0-bc8b-5fe3d9b3a7ef"
  "books.jpg"    = "$figma/8ff10f8e-c915-4dbf-a409-afe9b2557a11"
  "quaid.png"    = "$figma/7bc22a75-4fd5-4ba1-a3e3-f44c858f66d3.png"
  # 2) Classical statues from Wikimedia Commons (public domain / CC BY-SA, credited in the site footer)
  "statue-themis.jpg"    = "https://commons.wikimedia.org/wiki/Special:FilePath/0029MAN-Themis.jpg?width=900"
  "statue-socrates.jpg"  = "https://commons.wikimedia.org/wiki/Special:FilePath/Socrates_Louvre.jpg?width=900"
  "statue-plato.jpg"     = "https://commons.wikimedia.org/wiki/Special:FilePath/Plato_Silanion_Musei_Capitolini_MC1377.jpg?width=900"
  "statue-aristotle.jpg" = "https://commons.wikimedia.org/wiki/Special:FilePath/Aristotle_Altemps_Inv8575.jpg?width=900"
  "statue-apollo.jpg"    = "https://commons.wikimedia.org/wiki/Special:FilePath/Belvedere_Apollo_Pio-Clementino_Inv1015.jpg?width=900"
}
foreach ($name in $files.Keys) {
  $out = Join-Path $dir $name
  if ((Test-Path $out) -and ((Get-Item $out).Length -gt 5000)) { continue }
  try {
    Invoke-WebRequest -UseBasicParsing -Uri $files[$name] -OutFile $out -UserAgent $ua -TimeoutSec 60 -MaximumRedirection 5
    if ((Get-Item $out).Length -lt 5000) { throw "too small" }
    Write-Host "downloaded $name" -ForegroundColor Green
  } catch {
    Remove-Item $out -ErrorAction SilentlyContinue
    Write-Host "could not download $name - the site will skip it" -ForegroundColor Yellow
  }
}

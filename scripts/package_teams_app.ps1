param(
    [string]$AppDir = "$PSScriptRoot\..\teams-app",
    [string]$OutZip = "$PSScriptRoot\..\teams-app\sarathi-teams-app.zip",
    [switch]$AllowPlaceholders
)

$ErrorActionPreference = "Stop"

$manifestPath = Join-Path $AppDir "manifest.json"
$colorPath = Join-Path $AppDir "color.png"
$outlinePath = Join-Path $AppDir "outline.png"

foreach ($req in @($manifestPath, $colorPath, $outlinePath)) {
    if (-not (Test-Path $req)) {
        throw "Required file missing: $req"
    }
}

$rawManifest = Get-Content $manifestPath -Raw -Encoding UTF8
if (-not $AllowPlaceholders -and $rawManifest -match "PENDING_") {
    throw "Refusing to package manifest.json with unresolved PENDING_ placeholders. Complete company registration and metadata first."
}

$manifest = $rawManifest | ConvertFrom-Json
if ($manifest.name.short -ne "Sarathi") {
    throw "Unexpected manifest short name: $($manifest.name.short)"
}
$requiredScopes = @("personal", "team", "groupChat")
foreach ($s in $requiredScopes) {
    if ($manifest.bots[0].scopes -notcontains $s) {
        throw "Manifest bot missing required scope: $s"
    }
}

if (-not $AllowPlaceholders) {
    $guidPattern = "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    if ($manifest.id -notmatch $guidPattern) { throw "Invalid manifest.id UUID: $($manifest.id)" }
    if ($manifest.bots[0].botId -notmatch $guidPattern) { throw "Invalid botId UUID: $($manifest.bots[0].botId)" }
    foreach ($url in @($manifest.developer.websiteUrl, $manifest.developer.privacyUrl, $manifest.developer.termsOfUseUrl)) {
        if ($url -notmatch "^https://") { throw "Developer URL must use HTTPS: $url" }
    }
}

# Validate PNG magic + IHDR dimensions (color=192x192, outline=32x32)
function Assert-PngDimensions([string]$Path, [int]$ExpectedW, [int]$ExpectedH) {
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -lt 24) { throw "Invalid PNG file: $Path" }
    $w = ($bytes[16] -shl 24) -bor ($bytes[17] -shl 16) -bor ($bytes[18] -shl 8) -bor $bytes[19]
    $h = ($bytes[20] -shl 24) -bor ($bytes[21] -shl 16) -bor ($bytes[22] -shl 8) -bor $bytes[23]
    if ($w -ne $ExpectedW -or $h -ne $ExpectedH) {
        throw "PNG $Path has dimensions ${w}x${h}, expected ${ExpectedW}x${ExpectedH}"
    }
}

Assert-PngDimensions -Path $colorPath -ExpectedW 192 -ExpectedH 192
Assert-PngDimensions -Path $outlinePath -ExpectedW 32 -ExpectedH 32

if (Test-Path $OutZip) {
    Remove-Item $OutZip -Force
}

Compress-Archive -Path $manifestPath, $colorPath, $outlinePath -DestinationPath $OutZip -CompressionLevel Optimal
Write-Output "Created Teams app package: $OutZip"

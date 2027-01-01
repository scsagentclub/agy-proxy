$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Bin = Join-Path $Root "bin"
$Downloads = Join-Path $Root "downloads"
$MihomoUrl = "https://github.com/MetaCubeX/mihomo/releases/download/v1.19.34/mihomo-windows-amd64-compatible-v1.19.34.zip"
$MihomoSha256 = "cd6738d4648cc1a5f48049a1343b697ab510889d648f045c5c780fc1ab443a79"
$MihomoZip = Join-Path $Downloads "mihomo-windows-amd64-v1.19.34.zip"

New-Item -ItemType Directory -Force -Path $Bin, $Downloads | Out-Null

if (-not (Test-Path (Join-Path $Bin "mihomo.exe"))) {
    Write-Host "下载并校验 Mihomo Windows x64..."
    Invoke-WebRequest -Uri $MihomoUrl -OutFile $MihomoZip
    $ActualHash = (Get-FileHash -Path $MihomoZip -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ActualHash -ne $MihomoSha256) {
        Remove-Item $MihomoZip -Force -ErrorAction SilentlyContinue
        throw "Mihomo SHA-256 校验失败。"
    }
    $Extract = Join-Path $Downloads "mihomo-extract"
    Remove-Item $Extract -Recurse -Force -ErrorAction SilentlyContinue
    Expand-Archive -Path $MihomoZip -DestinationPath $Extract -Force
    $MihomoExe = Get-ChildItem -Path $Extract -Filter "mihomo.exe" -Recurse | Select-Object -First 1
    if ($null -eq $MihomoExe) { throw "压缩包中没有找到 mihomo.exe。" }
    Copy-Item $MihomoExe.FullName (Join-Path $Bin "mihomo.exe") -Force
    Remove-Item $Extract -Recurse -Force
}

$Agy = Join-Path $env:LOCALAPPDATA "agy\bin\agy.exe"
if (-not (Test-Path $Agy)) {
    Write-Host "安装官方 AGY Windows CLI..."
    irm https://antigravity.google/cli/install.ps1 | iex
}

if (-not (Test-Path $Agy)) {
    throw "没有找到 agy.exe。请单独运行官方安装命令后重试。"
}

Write-Host "Windows 二进制准备完成。接下来运行："
Write-Host "  py -3 `"$Root\setup_local.py`""

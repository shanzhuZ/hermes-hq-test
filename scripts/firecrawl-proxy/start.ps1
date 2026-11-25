# 启动 Firecrawl Key 轮换代理（默认 127.0.0.1:3010）
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not $env:FIRECRAWL_API_KEYS) {
    if (-not (Test-Path ".\keys.txt")) {
        Write-Host "请先设置 FIRECRAWL_API_KEYS 或复制 keys.example.txt -> keys.txt"
        exit 1
    }
}

python .\proxy.py

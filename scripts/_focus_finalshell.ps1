Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class WinApi {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}
"@
$p = Get-Process -Id 948 -ErrorAction SilentlyContinue
if (-not $p -or $p.MainWindowHandle -eq [IntPtr]::Zero) {
  $p = Get-Process | Where-Object { $_.MainWindowTitle -like 'FinalShell*' } | Select-Object -First 1
}
Write-Host "pid=$($p.Id) title=$($p.MainWindowTitle) hwnd=$($p.MainWindowHandle)"
[WinApi]::ShowWindow($p.MainWindowHandle, 9) | Out-Null
[WinApi]::SetForegroundWindow($p.MainWindowHandle) | Out-Null

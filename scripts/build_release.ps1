param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not $Version) {
    try {
        $Version = (git describe --tags --exact-match 2>$null).Trim()
    } catch {}
    if (-not $Version) { $Version = "v1.0.0" }
}
$SafeVer = ($Version -replace '[^a-zA-Z0-9._-]', '')
if (-not $SafeVer) { $SafeVer = "v1.0.0" }

$DistDir = Join-Path $Root "dist"
$StageDir = Join-Path $DistDir "VeloHUD-$SafeVer"
$ZipPath = Join-Path $DistDir "VeloHUD-$SafeVer-win64.zip"

if (Test-Path $StageDir) { Remove-Item -Recurse -Force $StageDir }
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
New-Item -ItemType Directory -Force -Path $StageDir | Out-Null

Write-Host "[1/3] Staging clean VeloHUD files..."
foreach ($f in @("README.md", "LICENSE")) {
    Copy-Item (Join-Path $Root $f) (Join-Path $StageDir $f)
}

New-Item -ItemType Directory -Force -Path `
    (Join-Path $StageDir "app"), `
    (Join-Path $StageDir "pages"), `
    (Join-Path $StageDir "config"), `
    (Join-Path $StageDir "assets\css"), `
    (Join-Path $StageDir "assets\js"), `
    (Join-Path $StageDir "assets\icons"), `
    (Join-Path $StageDir "osd\lhm"), `
    (Join-Path $StageDir "scripts") | Out-Null

Copy-Item (Join-Path $Root "scripts\*.bat") (Join-Path $StageDir "scripts\")

Copy-Item (Join-Path $Root "app\*.py") (Join-Path $StageDir "app\")
Copy-Item (Join-Path $Root "pages\*.html") (Join-Path $StageDir "pages\")
Copy-Item (Join-Path $Root "config\settings.example.json") (Join-Path $StageDir "config\")
Copy-Item (Join-Path $Root "assets\css\*") (Join-Path $StageDir "assets\css\")
Copy-Item (Join-Path $Root "assets\js\*") (Join-Path $StageDir "assets\js\")
Copy-Item (Join-Path $Root "assets\icons\*") (Join-Path $StageDir "assets\icons\")
Copy-Item (Join-Path $Root "osd\__init__.py") (Join-Path $StageDir "osd\")
Copy-Item (Join-Path $Root "osd\installer.cs") (Join-Path $StageDir "osd\")
Copy-Item (Join-Path $Root "osd\launcher.cs") (Join-Path $StageDir "osd\")
Copy-Item (Join-Path $Root "osd\uninstaller.cs") (Join-Path $StageDir "osd\")
Copy-Item (Join-Path $Root "osd\osd_host.cs") (Join-Path $StageDir "osd\")
Copy-Item (Join-Path $Root "osd\tray_host.cs") (Join-Path $StageDir "osd\")
if (Test-Path (Join-Path $Root "osd\lhm\cpu_fan_ctl.cs")) {
    Copy-Item (Join-Path $Root "osd\lhm\cpu_fan_ctl.cs") (Join-Path $StageDir "osd\lhm\")
}

Write-Host "[2/3] Compiling native Windows C# helpers (Setup.exe, VeloHUD.exe, Uninstall.exe, osd_host.exe & tray_host.exe)..."
$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$Wpf = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
if (-not (Test-Path $Csc)) {
    throw "C# compiler not found at $Csc"
}

$SetupOut = Join-Path $StageDir "Setup.exe"
$LauncherOut = Join-Path $StageDir "VeloHUD.exe"
$UninstallOut = Join-Path $StageDir "Uninstall.exe"
$IconPath = Join-Path $Root "assets\icons\velohud.ico"
$OsdOut = Join-Path $StageDir "osd\osd_host.exe"
$TrayOut = Join-Path $StageDir "osd\tray_host.exe"

& $Csc /nologo /target:winexe /optimize+ `
    "/out:$SetupOut" `
    "/win32icon:$IconPath" `
    /r:System.Windows.Forms.dll `
    /r:System.Drawing.dll `
    (Join-Path $Root "osd\installer.cs")
if ($LASTEXITCODE -ne 0) { throw "Failed to compile Setup.exe" }

& $Csc /nologo /target:winexe /optimize+ `
    "/out:$LauncherOut" `
    "/win32icon:$IconPath" `
    /r:System.Windows.Forms.dll `
    (Join-Path $Root "osd\launcher.cs")
if ($LASTEXITCODE -ne 0) { throw "Failed to compile VeloHUD.exe" }

& $Csc /nologo /target:winexe /optimize+ `
    "/out:$UninstallOut" `
    "/win32icon:$IconPath" `
    /r:System.Windows.Forms.dll `
    /r:System.Drawing.dll `
    (Join-Path $Root "osd\uninstaller.cs")
if ($LASTEXITCODE -ne 0) { throw "Failed to compile Uninstall.exe" }

& $Csc /nologo /target:winexe /optimize+ `
    "/out:$OsdOut" `
    "/r:$Wpf\PresentationCore.dll" `
    "/r:$Wpf\PresentationFramework.dll" `
    "/r:$Wpf\WindowsBase.dll" `
    /r:System.Xaml.dll `
    (Join-Path $Root "osd\osd_host.cs")
if ($LASTEXITCODE -ne 0) { throw "Failed to compile osd_host.exe" }

& $Csc /nologo /target:winexe /optimize+ `
    "/out:$TrayOut" `
    /r:System.Windows.Forms.dll `
    /r:System.Drawing.dll `
    (Join-Path $Root "osd\tray_host.cs")
if ($LASTEXITCODE -ne 0) { throw "Failed to compile tray_host.exe" }

Write-Host "[3/3] Creating Portable Release ZIP..."
Compress-Archive -Path $StageDir -DestinationPath $ZipPath -CompressionLevel Optimal
Remove-Item -Recurse -Force $StageDir

$SizeKB = [math]::Round((Get-Item $ZipPath).Length / 1KB, 1)
Write-Host "[OK] Built $ZipPath ($SizeKB KB)"

# Install-PILUN300.ps1 - pemasang PILUN Aplikasi 300 (per pengguna, tanpa admin).
# Menyalin aplikasi + Python privat ke %LOCALAPPDATA%\PILUN300 (folder writable,
# sesuai desain letak.py), memasang Google Drive for Desktop dari berkas resmi
# yang dibundel bila belum ada, membuat shortcut, lalu menjalankan wizard
# konfigurasi pertama. Data perkara di Drive TIDAK disentuh skrip ini.
$ErrorActionPreference = 'Stop'
$Sumber = Split-Path -Parent $MyInvocation.MyCommand.Path
$Target = Join-Path $env:LOCALAPPDATA 'PILUN300'
$AppDir = Join-Path $Target 'app'
$PyDir  = Join-Path $Target 'runtime'
$Python = Join-Path $PyDir 'python.exe'

Write-Host "== PILUN Aplikasi 300 - Pemasangan =="
Write-Host "Tujuan: $Target"
New-Item -ItemType Directory -Force -Path $Target | Out-Null

Write-Host "[1/4] Menyalin aplikasi + Python privat..."
# Upgrade AMAN: berkas konfigurasi/kredensial pengguna di app\config TIDAK ditimpa.
robocopy (Join-Path $Sumber 'app')     $AppDir /E /NFL /NDL /NJH /NJS /XF lokal.json google_oauth.json google_sheets_kunci.json | Out-Null
robocopy (Join-Path $Sumber 'runtime') $PyDir  /E /NFL /NDL /NJH /NJS | Out-Null
if (-not (Test-Path $Python)) { throw "Python privat tidak ditemukan di $Python" }

Write-Host "[2/4] Memeriksa Google Drive for Desktop..."
$driveAda = (Test-Path (Join-Path $env:ProgramFiles 'Google\Drive File Stream')) -or
            (Test-Path (Join-Path ${env:ProgramFiles(x86)} 'Google\Drive File Stream')) -or
            [bool](Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
                                     'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' `
                                     -ErrorAction SilentlyContinue |
                   Where-Object { $_.DisplayName -like 'Google Drive*' })
if ($driveAda) {
    Write-Host "      Google Drive sudah terpasang - dilewati (tidak ditimpa)."
} else {
    $setupDrive = Join-Path $Sumber 'komponen\GoogleDriveSetup.exe'
    Write-Host "      Memasang Google Drive for Desktop (resmi, dibundel)..."
    Start-Process -FilePath $setupDrive -ArgumentList '--silent' -Wait
    Write-Host "      Selesai. Sesudah ini LOGIN Drive dengan akun Google yang punya akses folder PILUN, dan tunggu sinkron folder PILUN selesai."
}

Write-Host "[3/4] Membuat shortcut 'PILUN 300' (Desktop + Start Menu)..."
$shell = New-Object -ComObject WScript.Shell
foreach ($lokasi in @([Environment]::GetFolderPath('Desktop'),
                      (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))) {
    $lnk = $shell.CreateShortcut((Join-Path $lokasi 'PILUN 300.lnk'))
    $lnk.TargetPath = $Python
    $lnk.Arguments = '"' + (Join-Path $AppDir 'launcher.py') + '"'
    $lnk.WorkingDirectory = $AppDir
    $lnk.Description = 'PILUN Aplikasi 300'
    $lnk.Save()
}

Write-Host "[4/4] Konfigurasi pertama (mencari folder PILUN di Drive)..."
Push-Location $AppDir
& $Python (Join-Path $AppDir 'wizard.py')
$kodeWizard = $LASTEXITCODE
Pop-Location
if ($kodeWizard -ne 0) {
    Write-Host "Wizard belum selesai (kode $kodeWizard) - wajar bila Drive belum login/sinkron. Jalankan lagi nanti: `"$Python`" `"$AppDir\wizard.py`""
}

Write-Host ""
Write-Host "Pemasangan selesai. LANGKAH MANUAL WAJIB sebelum login pertama:"
Write-Host "  Salin google_oauth.json ASLI dari developer ke folder: $AppDir\config"
Write-Host "  (tanpa berkas itu login Google tidak bisa jalan; berkas itu kredensial dan memang tidak dibundel)."
Write-Host "Lalu jalankan shortcut 'PILUN 300' di Desktop."

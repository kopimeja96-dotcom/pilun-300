# Install-PILUN300.ps1 -- pemasang PILUN 300 v0.2.0
# Per-pengguna (%LOCALAPPDATA%\PILUN300), tanpa admin. Hanya pemasang
# Google Drive for Desktop yang meminta izin administrator (UAC).
# Dijalankan oleh stub SFX (Setup_PILUN300.exe) atau Install-PILUN300.bat.
# Jeda akhir ditangani pemanggil (stub / pause di .bat), BUKAN di skrip ini.
# Kode keluar: 0 = sukses | 1 = galat | 10 = Drive wajib tetapi dibatalkan pengguna.
# Berkas ini sengaja ASCII murni agar aman di Windows PowerShell 5.1.

$ErrorActionPreference = 'Stop'

# ---------------- Konfigurasi ----------------
$Versi = '0.2.0'
$Sumber = $PSScriptRoot # isi paket: app\ dan runtime\
$SetupDir = if ($env:PILUN_SETUP_DIR) { $env:PILUN_SETUP_DIR } else { $PSScriptRoot }
$Tujuan = Join-Path $env:LOCALAPPDATA 'PILUN300'

$Python       = Join-Path $Tujuan 'runtime\python.exe'
$WizardPy     = Join-Path $Tujuan 'app\wizard.py'
$Launcher     = Join-Path $Tujuan 'app\launcher.py'
$NamaPintasan = 'PILUN 300'
$ConfigPengguna = @('lokal.json', 'google_oauth.json', 'google_sheets_kunci.json')

$DRIVE_URL = 'https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe'
$DRIVE_MIN = 100MB
$UnduhDir = Join-Path $env:TEMP 'PILUN300-drive'
$Log = Join-Path $env:TEMP ('PILUN300-setup-{0:yyyyMMdd-HHmmss}.log' -f (Get-Date))
$KODE_WIZARD_DRIVE_TIDAK_ADA = 3

function Tulis([string]$m) {
  Write-Host $m
  Add-Content -LiteralPath $Log -Value ('{0:HH:mm:ss} {1}' -f (Get-Date), $m)
}

# ---------------- Deteksi Drive ----------------
function Test-DriveTerpasang([switch]$Senyap) {
  # 1) Berkas: <ProgramFiles>\Google\Drive File Stream\<versi>\GoogleDriveFS.exe
  $pfs = @($env:ProgramW6432, $env:ProgramFiles) | Where-Object { $_ } | Select-Object -Unique
  foreach ($pf in $pfs) {
    $base = Join-Path $pf 'Google\Drive File Stream'
    if (Test-Path -LiteralPath $base) {
      $hit = Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue |
             Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'GoogleDriveFS.exe') } |
             Select-Object -First 1
      if ($hit) { if (-not $Senyap) { Tulis "Drive: terdeteksi via berkas $($hit.FullName)" }; return $true }
    }
  }
  # 2) Registri Uninstall: HKLM 64-bit, HKLM 32-bit, HKCU
  $akar = @(@('LocalMachine','Registry64'), @('LocalMachine','Registry32'), @('CurrentUser','Default'))
  foreach ($a in $akar) {
    try {
      $hive = [Microsoft.Win32.RegistryKey]::OpenBaseKey($a[0], $a[1])
      $k = $hive.OpenSubKey('SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall')
    } catch { continue }
    if (-not $k) { continue }
    foreach ($n in $k.GetSubKeyNames()) {
      $s = $k.OpenSubKey($n)
      if (-not $s) { continue }
      $dn = [string]$s.GetValue('DisplayName')
      $pb = [string]$s.GetValue('Publisher')
      $s.Close()
      if ($dn -like 'Google Drive*' -and $pb -like '*Google*') {
        $k.Close()
        if (-not $Senyap) { Tulis "Drive: terdeteksi via registri $($a[0])/$($a[1]) $n ($dn)" }
        return $true
      }
    }
    $k.Close()
  }
  if (-not $Senyap) { Tulis 'Drive: tidak terdeteksi' }
  return $false
}

# ---------------- Verifikasi pemasang ----------------
function Test-PemasangGoogle([string]$p) {
  if (-not $p -or -not (Test-Path -LiteralPath $p)) { return $false }
  $len = (Get-Item -LiteralPath $p).Length
  if ($len -lt $DRIVE_MIN) { Tulis "Verifikasi ${p}: ukuran $len byte, kurang dari batas"; return $false }
  $sig = Get-AuthenticodeSignature -LiteralPath $p
  $subj = if ($sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { '(tanpa sertifikat)' }
  $ok = ($sig.Status -eq 'Valid') -and ($subj -match 'O=Google LLC')
  Tulis "Verifikasi ${p}: $len byte / $($sig.Status) / $subj -> $ok"
  return $ok
}

function Get-PesanCurl([int]$rc) {
  switch ($rc) {
    6       { 'Tidak ada koneksi internet (nama server tidak ditemukan).' }
    7       { 'Tidak dapat tersambung ke server Google.' }
    28      { 'Waktu habis: koneksi terlalu lambat atau terputus.' }
    { $_ -in 18, 56 } { 'Koneksi terputus di tengah unduhan. Coba Lagi akan MELANJUTKAN unduhan.' }
    23      { 'Gagal menulis berkas: periksa ruang disk.' }
    default { "Unduhan gagal (curl kode $rc)." }
  }
}

# Mengembalikan jalur pemasang Drive yang sah, atau throw.
function Get-PemasangDrive {
  # a) Sideload: diperiksa ulang di setiap percobaan
  $sl = Join-Path $SetupDir 'GoogleDriveSetup.exe'
  if (Test-Path -LiteralPath $sl) {
    if (Test-PemasangGoogle $sl) { Tulis "Sideload dipakai: $sl"; return $sl }
    Tulis "Sideload DITOLAK (bukan pemasang resmi Google): $sl"
  }
  # b) Unduh (bisa dilanjutkan)
  New-Item -ItemType Directory -Force -Path $UnduhDir | Out-Null
  $part = Join-Path $UnduhDir 'GoogleDriveSetup.exe.part'
  $final = Join-Path $UnduhDir 'GoogleDriveSetup.exe'
  if (Test-PemasangGoogle $final) { Tulis 'Memakai hasil unduhan sebelumnya.'; return $final }
  if (Test-Path -LiteralPath $final) { Remove-Item -Force -LiteralPath $final }

  Tulis '[1/5] Mengunduh Google Drive for Desktop (sekitar 280 MB)...'
  $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
  if (Test-Path -LiteralPath $curl) {
    if (Test-Path -LiteralPath $part) { Tulis "Melanjutkan dari $((Get-Item -LiteralPath $part).Length) byte" }
    & $curl -L --fail --retry 3 --retry-delay 5 --connect-timeout 20 --progress-bar -C - -o $part $DRIVE_URL
    $rc = $LASTEXITCODE
    Tulis "curl selesai, kode $rc"
    if ($rc -ne 0) { throw (Get-PesanCurl $rc) }
  } else {
    Tulis 'curl.exe tidak ada, memakai BITS (tidak bisa dilanjutkan).'
    if (Test-Path -LiteralPath $part) { Remove-Item -Force -LiteralPath $part }
    try { Start-BitsTransfer -Source $DRIVE_URL -Destination $part -ErrorAction Stop }
    catch { throw "Unduhan gagal: $($_.Exception.Message)" }
  }
  Move-Item -Force -LiteralPath $part -Destination $final
  if (-not (Test-PemasangGoogle $final)) {
    Remove-Item -Force -LiteralPath $final -ErrorAction SilentlyContinue
    throw 'Berkas unduhan tidak lengkap atau tidak bertanda tangan resmi Google. Coba Lagi akan mengunduh ulang dari awal.'
  }
  return $final
}

# ---------------- Pemasang Drive ----------------
function Install-Drive([string]$exe) {
  Tulis '[2/5] Memasang Google Drive for Desktop. Jendela izin administrator (UAC) akan muncul...'
  try {
    $p = Start-Process -FilePath $exe -ArgumentList '--silent','--desktop_shortcut' -Verb RunAs -Wait -PassThru
  } catch {
    $msg = $_.Exception.Message
    Tulis "Start-Process gagal: $msg"
    if ($msg -match 'cancel|dibatalkan|1223') {
      throw 'Izin administrator (UAC) ditolak. Google Drive for Desktop wajib dipasang dengan izin administrator.'
    }
    throw "Pemasang Google Drive tidak dapat dijalankan: $msg"
  }
  $kode = if ($p -and $null -ne $p.ExitCode) { $p.ExitCode } else { 'tidak diketahui' }
  Tulis "Exit code pemasang Drive: $kode"
  for ($i = 0; $i -lt 24; $i++) {
    if (Test-DriveTerpasang -Senyap) { [void](Test-DriveTerpasang); return }
    Start-Sleep -Seconds 5
  }
  throw "Pemasang Google Drive selesai (kode $kode) tetapi Drive tidak terdeteksi."
}

function Read-CobaLagi([string]$pesan) {
  Add-Type -AssemblyName System.Windows.Forms
  $teks = $pesan + "`r`n`r`nGoogle Drive for Desktop WAJIB untuk PILUN 300.`r`n`r`n" +
          "Coba Lagi: setelah internet tersambung, atau setelah GoogleDriveSetup.exe resmi " +
          "diletakkan di folder:`r`n$SetupDir`r`n`r`n" +
          "Batal: pemasangan dihentikan. Belum ada berkas PILUN 300 yang disalin."
  $owner = New-Object System.Windows.Forms.Form
  $owner.TopMost = $true
  try {
    $r = [System.Windows.Forms.MessageBox]::Show($owner, $teks, 'PILUN 300 - Google Drive',
         [System.Windows.Forms.MessageBoxButtons]::RetryCancel,
         [System.Windows.Forms.MessageBoxIcon]::Error)
  } finally { $owner.Dispose() }
  return ($r -eq [System.Windows.Forms.DialogResult]::Retry)
}

# Mengembalikan $true bila Drive terpasang, $false bila pengguna membatalkan.
function Confirm-Drive {
  Tulis '[1/5] Memeriksa Google Drive for Desktop...'
  if (Test-DriveTerpasang) { Tulis '[2/5] Google Drive sudah terpasang, dilewati.'; return $true }
  $percobaan = 0
  while ($true) {
    $percobaan++
    Tulis "Percobaan pemasangan Drive ke-$percobaan"
    try {
      Install-Drive (Get-PemasangDrive)
      Remove-Item -Recurse -Force -LiteralPath $UnduhDir -ErrorAction SilentlyContinue
      return $true
    } catch {
      Tulis "GAGAL: $($_.Exception.Message)"
      if (-not (Read-CobaLagi "Google Drive for Desktop belum bisa dipasang.`r`n$($_.Exception.Message)")) {
        return $false
      }
    }
  }
}

# ---------------- Salin, pintasan, wizard ----------------
function Invoke-Robocopy([string]$dari, [string]$ke, [string[]]$opsi) {
  & robocopy $dari $ke @opsi /R:2 /W:2 /NFL /NDL /NP /NJH /NJS | Out-Null
  $rc = $LASTEXITCODE
  Tulis "robocopy $dari -> ${ke}: kode $rc"
  if ($rc -ge 8) { throw "Gagal menyalin $dari (robocopy kode $rc)." }
}

function New-Pintasan([string]$lnk) {
  $ws = New-Object -ComObject WScript.Shell
  $s = $ws.CreateShortcut($lnk)
  $s.TargetPath       = $Python
  $s.Arguments        = '"' + $Launcher + '"'
  $s.WorkingDirectory = Join-Path $Tujuan 'app'
  $s.Save()
  Tulis "Pintasan: $lnk -> $Python `"$Launcher`""
}

# ================= ALUR UTAMA =================
try {
  Tulis "PILUN 300 v$Versi - pemasangan dimulai"
  Tulis "Paket: $Sumber | Folder Setup: $SetupDir | Tujuan: $Tujuan"
  foreach ($d in 'app', 'runtime') {
    if (-not (Test-Path -LiteralPath (Join-Path $Sumber $d))) { throw "Paket rusak: folder $d tidak ditemukan di $Sumber" }
  }

  # [1/5] + [2/5] Drive WAJIB, sebelum berkas apa pun disalin
  if (-not (Confirm-Drive)) {
    Tulis 'Dibatalkan pengguna: Google Drive for Desktop belum terpasang. Tidak ada berkas yang disalin.'
    Write-Host "Log: $Log"
    exit 10
  }

  # [3/5] Salin aplikasi + runtime (berkas config milik pengguna tidak ditimpa)
  Tulis "[3/5] Menyalin aplikasi ke $Tujuan ..."
  Invoke-Robocopy (Join-Path $Sumber 'app') (Join-Path $Tujuan 'app') (@('/E', '/XF') + $ConfigPengguna)

  $runtimeTujuan = Join-Path $Tujuan 'runtime'
  if ($runtimeTujuan -notlike '*\PILUN300\runtime') { throw "Jalur runtime tidak wajar, /MIR dibatalkan: $runtimeTujuan" }
  Invoke-Robocopy (Join-Path $Sumber 'runtime') $runtimeTujuan @('/MIR')

  $sisa = Join-Path $Tujuan 'komponen'
  if (Test-Path -LiteralPath $sisa) {
    Remove-Item -Recurse -Force -LiteralPath $sisa -ErrorAction SilentlyContinue
    Tulis "Sisa v0.1 dibersihkan: $sisa"
  }
  if (-not (Test-Path -LiteralPath $Python))   { throw "Runtime tidak lengkap: $Python tidak ada." }
  if (-not (Test-Path -LiteralPath $Launcher)) { throw "Aplikasi tidak lengkap: $Launcher tidak ada." }

  # [4/5] Pintasan
  Tulis '[4/5] Membuat pintasan Desktop dan Start Menu...'
  New-Pintasan (Join-Path ([Environment]::GetFolderPath('Desktop'))  "$NamaPintasan.lnk")
  New-Pintasan (Join-Path ([Environment]::GetFolderPath('Programs'))  "$NamaPintasan.lnk")

  # [5/5] Wizard jalan pertama (gagal = peringatan, pemasangan tetap selesai)
  Tulis '[5/5] Menjalankan wizard jalan pertama...'
  try {
    Push-Location (Join-Path $Tujuan 'app')
    & $Python $WizardPy
    $rcw = $LASTEXITCODE
  } catch {
    $rcw = -1; Tulis "Wizard tidak dapat dijalankan: $($_.Exception.Message)"
  } finally { Pop-Location }
  Tulis "Wizard selesai, kode $rcw"
  switch ($rcw) {
    0 { }
    2 { Tulis 'PERINGATAN: folder PILUN di Google Drive belum ditemukan. Pastikan sudah login Drive dan folder PILUN tersinkron, lalu buka pintasan PILUN 300.' }
    3 { Tulis 'PERINGATAN: wizard tidak menemukan Google Drive for Desktop. Jalankan ulang Setup_PILUN300.exe.' }
    6 { Tulis 'PERINGATAN: lokal.json tidak sah. Periksa berkas di folder app\config, lalu buka pintasan PILUN 300.' }
    default { Tulis "PERINGATAN: wizard berhenti dengan kode $rcw. Jalankan ulang dari pintasan '$NamaPintasan'." }
  }

  Tulis ''
  Tulis 'PENTING: masuk sekarang memakai username + PIN (google_oauth.json tidak lagi dipakai).'
  Tulis 'Bila belum ada PIN, tetapkan PIN pengelola pertama lewat atur_pin_awal.py di folder app.'
  Tulis "Pemasangan selesai. Log: $Log"
  exit 0
} catch {
  Tulis "GALAT: $($_.Exception.Message)"
  Write-Host "Log: $Log"
  exit 1
}

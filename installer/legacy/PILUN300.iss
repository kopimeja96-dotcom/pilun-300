; TIDAK DIPAKAI. Jalur resmi sejak v0.1 adalah SFX Go + Install-PILUN300.ps1. Disimpan sebagai rujukan.
; PILUN300.iss - skrip Inno Setup untuk PILUN Aplikasi 300.
; Dibangun di mesin Windows dengan Inno Setup 6 dari folder repo:
;   iscc installer\PILUN300.iss
; mengharapkan staging rilis di ..\dist\PILUN300 (hasil bangun-rilis).
; CATATAN STATUS: skrip ini BELUM pernah dibangun di mesin Windows
; (VM pembangunan Linux tidak punya Inno/Wine) - rilis v0.1.0-uji memakai
; paket ZIP + Install-PILUN300.ps1. Uji build .exe pertama = pekerjaan Windows.
#define MyAppName "PILUN 300"
#define MyAppVersion "0.1.0-uji"

[Setup]
AppId={{8F3A2C41-6B7E-4E2A-9C1D-PILUN300APP01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
; Per-pengguna & writable (desain letak.py/pengaturan.py) - BUKAN Program Files.
DefaultDirName={localappdata}\PILUN300
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Setup_PILUN300
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "..\dist\PILUN300\app\*"; DestDir: "{app}\app"; Flags: recursesubdirs ignoreversion
Source: "..\dist\PILUN300\runtime\*"; DestDir: "{app}\runtime"; Flags: recursesubdirs ignoreversion
Source: "..\dist\PILUN300\komponen\GoogleDriveSetup.exe"; DestDir: "{tmp}"; Flags: dontcopy

[Icons]
Name: "{autodesktop}\PILUN 300"; Filename: "{app}\runtime\python.exe"; Parameters: """{app}\app\launcher.py"""; WorkingDir: "{app}\app"
Name: "{autoprograms}\PILUN 300"; Filename: "{app}\runtime\python.exe"; Parameters: """{app}\app\launcher.py"""; WorkingDir: "{app}\app"

[Run]
; Wizard konfigurasi pertama (boleh gagal wajar bila Drive belum sinkron).
Filename: "{app}\runtime\python.exe"; Parameters: """{app}\app\wizard.py"""; WorkingDir: "{app}\app"; Flags: postinstall waituntilterminated; Description: "Konfigurasi pertama (cari folder PILUN di Drive)"

[Code]
function DriveTerpasang: Boolean;
begin
  Result := FileExists(ExpandConstant('{pf}\Google\Drive File Stream\GoogleDriveFS.exe'))
         or RegKeyExists(HKLM, 'SOFTWARE\Google\DriveFS');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Kode: Integer;
begin
  if (CurStep = ssPostInstall) and (not DriveTerpasang) then
  begin
    ExtractTemporaryFile('GoogleDriveSetup.exe');
    Exec(ExpandConstant('{tmp}\GoogleDriveSetup.exe'), '--silent', '',
         SW_SHOW, ewWaitUntilTerminated, Kode);
  end;
end;

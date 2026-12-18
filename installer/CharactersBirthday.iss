; Inno Setup 6 script: standard per-machine Windows installer for CharactersBirthday.
; Build with build_windows_installer.ps1 (passes MyAppVersion / BuildDir / OutputDir / IconFile).
; User data lives in %APPDATA%\CharactersBirthday and is never stored under Program Files.

#ifndef MyAppVersion
  #define MyAppVersion "1.0.9"
#endif
#ifndef BuildDir
  #define BuildDir "..\dist\CharactersBirthday"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
#ifndef IconFile
  #define IconFile "app.ico"
#endif

#define MyAppName "角色生日倒计时"
#define MyAppExeName "CharactersBirthday.exe"
#define MyAppPublisher "xiaomu4326"
#define MyAppURL "https://github.com/xiaomu4326/CharactersBirthday"

[Setup]
AppId={{8F3C2D61-4B7A-4E9C-9A15-6D2E7C1F0B44}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
DefaultDirName={autopf}\CharactersBirthday
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=CharactersBirthday-v{#MyAppVersion}-win64-setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
DisableWelcomePage=no
DisableReadyPage=no
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
UsePreviousAppDir=yes
UsePreviousTasks=yes
LanguageDetectionMethod=uilanguage
ShowLanguageDialog=auto

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
chinesesimplified.OldDataTitle=旧版角色数据（可选）
chinesesimplified.OldDataDescription=如果你之前使用过 zip 免安装版，可以在下面选择旧版的 data 文件夹（或旧版程序所在文件夹）；安装后首次启动会自动把角色数据、收藏和语言设置迁移到用户数据目录 AppData\\Roaming\\CharactersBirthday。留空表示全新安装；以后也可以用应用内的导出 / 导入 JSON 功能迁移。%n%n旧版文件夹只会被读取，不会被修改或删除。
chinesesimplified.OldDataLabel=旧版数据文件夹（可选）：
chinesesimplified.OldDataBrowse=浏览...
chinesesimplified.OldDataBrowsePrompt=选择旧版程序的数据文件夹（data）
chinesesimplified.OldDataNotFound=文件夹不存在：%1%n%n请重新选择，或留空跳过。
chinesesimplified.OldDataInvalid=所选文件夹中没有找到旧版角色数据（characters_birthday_data.json）。%n%n请选择旧版的 data 文件夹或旧版程序所在的文件夹，或者留空跳过。
english.OldDataTitle=Old character data (optional)
english.OldDataDescription=If you used an older portable ZIP version, you can choose its data folder (or the folder containing the old program) below. On first launch the app copies your characters, favorites and language setting into your user data folder AppData\\Roaming\\CharactersBirthday. Leave empty for a fresh install; you can also use the in-app Export / Import JSON feature later.%n%nThe old folder is only read, never modified or deleted.
english.OldDataLabel=Old data folder (optional):
english.OldDataBrowse=Browse...
english.OldDataBrowsePrompt=Select the data folder of the old portable version
english.OldDataNotFound=The folder does not exist: %1%n%nPlease choose another folder, or leave it empty to skip.
english.OldDataInvalid=No old character data (characters_birthday_data.json) was found in the selected folder.%n%nPlease select the old data folder or the folder containing the old program, or leave it empty to skip.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "{#MyAppName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\legacy_data_source.txt"

[Code]
var
  LegacyPage: TWizardPage;
  LegacyEdit: TNewEdit;
  LegacyBrowseButton: TNewButton;

procedure BrowseLegacyFolder(Sender: TObject);
var
  Dir: String;
begin
  Dir := LegacyEdit.Text;
  if BrowseForFolder(CustomMessage('OldDataBrowsePrompt'), Dir, '') then
    LegacyEdit.Text := Dir;
end;

procedure InitializeWizard;
var
  LegacyParam: String;
begin
  LegacyPage := CreateCustomPage(wpSelectDir,
    CustomMessage('OldDataTitle'),
    CustomMessage('OldDataDescription'));
  LegacyEdit := TNewEdit.Create(LegacyPage);
  LegacyEdit.Parent := LegacyPage.Surface;
  LegacyEdit.Left := 0;
  LegacyEdit.Top := 26;
  LegacyEdit.Width := LegacyPage.SurfaceWidth - 110;
  LegacyEdit.Text := '';
  LegacyBrowseButton := TNewButton.Create(LegacyPage);
  LegacyBrowseButton.Parent := LegacyPage.Surface;
  LegacyBrowseButton.Left := LegacyEdit.Width + 10;
  LegacyBrowseButton.Top := 24;
  LegacyBrowseButton.Width := 96;
  LegacyBrowseButton.Caption := CustomMessage('OldDataBrowse');
  LegacyBrowseButton.OnClick := @BrowseLegacyFolder;
  LegacyParam := RemoveQuotes(ExpandConstant('{param:LEGACY_DATA|}'));
  if LegacyParam <> '' then
    LegacyEdit.Text := LegacyParam;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Dir: String;
begin
  Result := True;
  if (LegacyPage <> nil) and (CurPageID = LegacyPage.ID) then
  begin
    Dir := Trim(LegacyEdit.Text);
    if Dir <> '' then
    begin
      if not DirExists(Dir) then
      begin
        MsgBox(FmtMessage(CustomMessage('OldDataNotFound'), [Dir]), mbError, MB_OK);
        Result := False;
      end
      else if (not FileExists(AddBackslash(Dir) + 'characters_birthday_data.json')) and
              (not FileExists(AddBackslash(Dir) + 'data\characters_birthday_data.json')) then
      begin
        MsgBox(CustomMessage('OldDataInvalid'), mbError, MB_OK);
        Result := False;
      end;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Dir: String;
  PointerFile: String;
begin
  if CurStep = ssPostInstall then
  begin
    Dir := Trim(LegacyEdit.Text);
    PointerFile := ExpandConstant('{app}\legacy_data_source.txt');
    if Dir <> '' then
      SaveStringToFile(PointerFile, Dir + #13#10, False)
    else
      DeleteFile(PointerFile);
  end;
end;

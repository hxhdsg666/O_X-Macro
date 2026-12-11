; Inno Setup 脚本 —— O_X Macro 安装包
; 由 packaging/build.py 调用：
;   ISCC.exe /DAppBuildDir=<onedir目录> /DAppOutputDir=<输出目录> O_X_Macro.iss

#define MyAppName "O_X Macro"
#define MyAppVersion "1.0.2"
#define MyAppPublisher "O_X"
#define MyAppURL "https://github.com/hxhdsg666/O_X-Macro"
#define MyAppExeName "O_X Macro.exe"
; 安装向导品牌图（由 packaging/build.py 从本机头像生成）
#ifndef AppAssetsDir
  #define AppAssetsDir "..\app\assets\brand"
#endif

#ifndef AppBuildDir
  #define AppBuildDir "output\O_X Macro"
#endif
#ifndef AppOutputDir
  #define AppOutputDir "output"
#endif

[Setup]
AppId={{8E6A2C71-9D43-4B1E-9F2A-7C5D8E3A1B64}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
; 装到当前用户目录，不需要管理员权限
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=no
AllowNoIcons=yes
OutputDir={#AppOutputDir}
OutputBaseFilename=O_X_Macro_Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; 品牌外观：左侧大图 + 左上角小图标（用户孩子头像）
WizardImageFile={#AppAssetsDir}\wizard.bmp
WizardSmallImageFile={#AppAssetsDir}\wizard_small.bmp
SetupIconFile={#AppAssetsDir}\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
ArchitecturesAllowed=x64 arm64
ArchitecturesInstallIn64BitMode=x64 arm64

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "chinesesimplified"; MessagesFile: "lang\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "githublink"; Description: "Open GitHub project page"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#AppBuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: quicklaunchicon
Name: "{group}\GitHub · Source Code"; Filename: "{#MyAppURL}"; Tasks: githublink

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Messages]
english.BeveledLabel=Open Source
chinesesimplified.BeveledLabel=开源软件

[Code]
{ Write the wizard-selected language into a marker file, so the app can
  pick it up on first run. ExpandConstant reads the language ID below.
  This only applies when the user has never chosen a language before. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  LangFile: String;
  LangName: String;
begin
  if CurStep = ssPostInstall then
  begin
    LangFile := AddBackslash(ExpandConstant('{app}')) + 'install_lang.txt';
    LangName := ExpandConstant('{LANGUAGE}');
    SaveStringToFile(LangFile, LangName, False);
  end;
end;

{ 卸载前后：提示用户数据保留、清理语言标记 }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  LangFile: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    LangFile := AddBackslash(ExpandConstant('{app}')) + 'install_lang.txt';
    if FileExists(LangFile) then
      DeleteFile(LangFile);
  end;
end;

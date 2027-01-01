; Inno Setup 6.7 脚本 —— huXuh's Macro 安装包
; 由 packaging/build.py 调用：
;   ISCC.exe /DAppBuildDir=<onedir目录> /DAppOutputDir=<输出目录> huXuh_Macro.iss
;
; 外观沿用主程序「精密操作台」：铝灰背景 + 石墨品牌卡 + 青柠标记；
; 需要 Inno Setup 6.7+（自定义向导背景图/配色）。

#define MyAppName "huXuh's Macro"
#define MyAppVersion "1.3.0"
#define MyAppPublisher "huXuh"
#define MyAppURL "https://github.com/hxhdsg666/huXuh-Macro"
#define MyAppExeName "huXuh's Macro.exe"
#ifndef MyOutputBase
  #define MyOutputBase "huXuh_Macro_Setup"
#endif
; 安装向导品牌图（由 packaging/build.py 从本机头像 + 仓库字体生成）
#ifndef AppAssetsDir
  #define AppAssetsDir "..\app\assets\brand"
#endif

#ifndef AppBuildDir
  #define AppBuildDir "output\huXuh's Macro"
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
AppComments=Local macro studio - record, replay, auto-click and AI-generated macros.
VersionInfoVersion={#MyAppVersion}.0
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoCopyright=Copyright (c) huXuh's Macro contributors
; 装到当前用户目录，普通权限即可安装（不弹 UAC）
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=no
; 显示欢迎页：左侧品牌卡 + 自定义欢迎文案（Inno 默认隐藏欢迎页）
DisableWelcomePage=no
AllowNoIcons=yes
OutputDir={#AppOutputDir}
OutputBaseFilename={#MyOutputBase}
Compression=lzma2/max
SolidCompression=yes
; ---- 外观：铝灰 + 石墨品牌卡（Inno Setup 6.7+）----
WizardStyle=modern light
WizardImageFile={#AppAssetsDir}\wizard.bmp
WizardImageBackColor=#1B1D1F
WizardSmallImageFile={#AppAssetsDir}\wizard_small.bmp
WizardSmallImageBackColor=#E5E5E1
WizardBackColor=#E5E5E1
WizardBackImageFile={#AppAssetsDir}\wizard_back.png
SetupIconFile={#AppAssetsDir}\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
ArchitecturesAllowed=x64compatible arm64
ArchitecturesInstallIn64BitMode=x64compatible arm64

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "chinesesimplified"; MessagesFile: "lang\ChineseSimplified.isl"

; 快捷方式与启动任务由自绘安装前端按用户勾选传入 /TASKS=
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:ExtraGroup}"
Name: "startmenuicon"; Description: "{cm:StartMenuDesc}"; GroupDescription: "{cm:ExtraGroup}"
Name: "autostart"; Description: "{cm:AutoStartDesc}"; GroupDescription: "{cm:ExtraGroup}"
Name: "taskbarpin"; Description: "{cm:TaskbarDesc}"; GroupDescription: "{cm:ExtraGroup}"; Flags: unchecked

[InstallDelete]
; 覆盖安装前先清掉旧主程序 exe（文件名已随新品牌更换），避免新旧两个 exe 并存
Type: files; Name: "{app}\*.exe"

[Files]
Source: "{#AppBuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; Comment 会写入 .lnk 的 IShellLink Description，鼠标悬停桌面图标时作为介绍气泡显示
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Comment: "{cm:AppShortcutComment}"; Tasks: startmenuicon
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Comment: "{cm:AppShortcutComment}"; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Comment: "{cm:AppShortcutComment}"; Tasks: taskbarpin

[Dirs]
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar"; Tasks: taskbarpin; Flags: uninsneveruninstall

[Registry]
; 开机自启动：与设置页开关读写同一处（HKCU Run），卸载时自动清掉
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "huXuh's Macro"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
Filename: "{#MyAppURL}"; Description: "{cm:VisitProject}"; Flags: shellexec postinstall nowait skipifsilent unchecked

[Messages]
; 欢迎页标题/简介带多行排版，在 [Code] InitializeWizard 里按语言直接赋值
english.SelectTasksLabel2=Choose the extras you want, then click Next. Both can be changed later inside the app.
english.FinishedHeadingLabel=huXuh's Macro is ready to use
english.FinishedLabel=huXuh's Macro has been installed. Macros, settings, AI chats and screenshots stay on this device - uninstalling never deletes them.
chinesesimplified.SelectTasksLabel2=选择需要的附加选项，然后点击「下一步」。这些选项之后也能在软件设置里更改。
chinesesimplified.FinishedHeadingLabel=huXuh's Macro 已准备就绪
chinesesimplified.FinishedLabel=huXuh's Macro 已安装完成。宏、设置、AI 会话与截图都保存在本机用户目录，卸载不会删除它们。

[CustomMessages]
english.ExtraGroup=Shortcuts and startup
english.AutoStartDesc=Start huXuh's Macro automatically when I sign in to Windows
english.StartMenuDesc=Create a Start Menu shortcut
english.TaskbarDesc=Add a shortcut to the taskbar
english.VisitProject=Open the GitHub project page
english.AppShortcutComment=huXuh's Macro - Local macro studio: record and replay, auto-click, script library and AI macros. Everything stays on this device.
chinesesimplified.ExtraGroup=快捷方式与启动
chinesesimplified.AutoStartDesc=开机自动启动 huXuh's Macro（登录 Windows 后自动运行）
chinesesimplified.StartMenuDesc=创建开始菜单快捷方式
chinesesimplified.TaskbarDesc=添加任务栏快捷方式
chinesesimplified.VisitProject=打开 GitHub 项目主页
chinesesimplified.AppShortcutComment=huXuh's Macro · 本机鼠标宏工作室｜录制回放 · 连点器 · 脚本库 · AI 生成宏，全部在本机完成

[Code]
{ 欢迎页：品牌标题用 Chr(39) 拼接撇号，避免 Pascal 单引号字符串转义歧义。 }
procedure InitializeWizard;
var
  Title: String;
  Desc: String;
begin
  if ActiveLanguage = 'chinesesimplified' then
  begin
    Title := 'huXuh' + Chr(39) + 's Macro';
    Desc := '本机宏工作室：录制回放、连点、脚本库与 AI 生成宏，全部在本机完成。' + #13#10#13#10 +
            '安装到当前用户目录，无需管理员权限。';
  end
  else
  begin
    Title := 'huXuh' + Chr(39) + 's Macro';
    Desc := 'Local macro studio - record, replay, auto-click and script with AI.' + #13#10#13#10 +
            'Installs to your user folder. No administrator rights needed.';
  end;
  { 与主程序「精密操作台」统一字体：正文微软雅黑 UI，标题等线加粗 }
  WizardForm.Font.Name := 'Microsoft YaHei UI';
  WizardForm.WelcomeLabel1.Font.Name := 'DengXian';
  WizardForm.WelcomeLabel1.Font.Style := [fsBold];
  WizardForm.WelcomeLabel1.Font.Size := 16;
  WizardForm.WelcomeLabel1.Caption := Title;
  WizardForm.WelcomeLabel2.Font.Name := 'Microsoft YaHei UI';
  WizardForm.WelcomeLabel2.Caption := Desc;
  WizardForm.WelcomeLabel2.Top := WizardForm.WelcomeLabel1.Top +
    WizardForm.WelcomeLabel1.Height + 12;
end;

{ Write the wizard-selected language into a marker file, so the app can
  pick it up on first run. ActiveLanguage returns the language's internal
  name from [Languages] (english / chinesesimplified).
  This only applies when the user has never chosen a language before. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  LangFile: String;
  LangName: String;
begin
  if CurStep = ssPostInstall then
  begin
    LangFile := AddBackslash(ExpandConstant('{app}')) + 'install_lang.txt';
    LangName := ActiveLanguage;
    SaveStringToFile(LangFile, LangName, False);
  end;
end;

{ 卸载后：清理语言标记（用户数据独立于安装目录，不删） }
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

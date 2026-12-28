#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

#define AppName "顺点 ClickFlow"
#define AppExe "ClickFlow.exe"

[Setup]
AppId={{B7F3E1C2-5A64-4D0B-9F1E-2C8A7D6E5B41}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=ClickFlow
AppPublisherURL=https://github.com/np7205750-web/clickflow
DefaultDirName={localappdata}\ClickFlow
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ClickFlow-Setup-{#AppVersion}
SetupIconFile=..\assets\clickflow.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE

[Languages]
; 优先用中文界面；若本机 Inno Setup 没带简体中文语言包，则退回英文，保证一定能编译出安装包
#if FileExists("C:\Program Files (x86)\Inno Setup 6\Languages\ChineseSimplified.isl")
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#else
Name: "english"; MessagesFile: "compiler:Default.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "立即运行 {#AppName}"; Flags: nowait postinstall skipifsilent

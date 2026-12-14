; 黑虎AI智剪 Windows 安装程序脚本（Inno Setup 6）
; 构建：ISCC.exe installer\windows\heihu.iss
;
; 升级策略：
;   - AppId 固定，新版本直接覆盖安装，自动沿用旧安装目录；
;   - 不使用 ignoreversion：带版本信息的 exe/dll/pyd 版本相同时跳过写入，
;     只更新有变化的程序文件（未变化的文件不重复落盘）；
;   - 用户数据（%LOCALAPPDATA%\JJYB_AI_SmartCut：数据库、上传、输出、配置、日志）
;     不在安装目录内，升级与卸载都不会删除。

#define MyAppName "黑虎AI智剪"
; 版本号优先由构建脚本传入（ISCC /DMyAppVersion=x.y.z，取自 backend/__init__.py）；
; 未传入时回退读取已构建程序的版本资源信息，避免安装包版本与被打包程序不一致。
#ifndef MyAppVersion
  #define MyAppVersion GetFileVersion(AddBackslash(SourcePath) + "..\dist\黑虎AI智剪\黑虎AI智剪.exe")
#endif
#define MyAppPublisher "黑虎AI智剪开发团队"
#define MyAppExeName "黑虎AI智剪.exe"
#define BuildDir "..\dist\黑虎AI智剪"

[Setup]
AppId={{8E9F2C64-3B7A-4D51-9F0C-2A1E6B5D7C11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\release\windows
OutputBaseFilename=黑虎AI智剪-Setup-{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
UsePreviousAppDir=yes
UsePreviousTasks=yes
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务:"; Flags: unchecked

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "启动 {#MyAppName}"; Flags: nowait postinstall skipifsilent
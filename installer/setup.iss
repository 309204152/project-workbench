; ---------------------------------------------------------------
; 项目管理工作台 - 安装包脚本（Inno Setup 6）
; 编译：ISCC.exe installer\setup.iss   或直接运行 build_setup.bat
; 相对路径均以本文件所在目录（installer\）为基准
; ---------------------------------------------------------------

#define MyAppName "项目管理工作台"
#define MyAppVersion "1.1.14"
; 发行者名称：打包发布前改成你自己的公司或团队名，会显示在安装包属性与「应用和功能」里
#define MyAppPublisher "Project Workbench"
#define MyAppExeName "项目管理工作台.exe"

[Setup]
; AppId 一旦发布就不能改，否则新版本无法覆盖升级旧版本
AppId={{A7E4C9F2-3B5D-4E81-9C6A-1F8D2B7E4A93}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; 默认按当前用户安装，不需要管理员权限、不弹 UAC；
; 有管理员权限的用户可在安装向导里切换为「为所有用户安装」
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist_setup
; 产物名用 ASCII：中文名上传到 GitHub Release 会被压成下划线（_v1.1.8_.exe）
OutputBaseFilename=ProjectWorkbench-v{#MyAppVersion}-Setup
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
AllowNoIcons=yes
; 升级安装时自动关闭正在运行的旧版本，避免文件占用
CloseApplications=yes
RestartApplications=no
MinVersion=6.1sp1
VersionInfoVersion=1.1.14.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} 安装程序
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion=1.1.14.0
VersionInfoCopyright=Copyright (C) 2026 {#MyAppPublisher}

[Languages]
Name: "cn"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "..\dist_app\{#MyAppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
{ 卸载后提示：程序目录已清空，但配置与数据库不会被动 }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
  begin
    MsgBox('卸载完成。' + #13#10#13#10 +
           '说明：你的账号配置和项目数据库不会被删除。' + #13#10 +
           '数据库文件在你当初设定的位置（默认为共享盘或本机数据目录），' + #13#10 +
           '配置保存在当前用户的 AppData 目录下。' + #13#10#13#10 +
           '如确认不再使用，可自行删除上述文件。',
           mbInformation, MB_OK);
  end;
end;

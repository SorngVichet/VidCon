; Inno Setup script - makes a normal "Next > Next > Install" Windows installer
[Setup]
AppName=Video Converter
AppVersion=1.0
AppPublisher=Video Converter
DefaultDirName={autopf}\Video Converter
DefaultGroupName=Video Converter
OutputDir=installer_output
OutputBaseFilename=VideoConverter_Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\VideoConverter.exe
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Files]
Source: "dist\VideoConverter.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Video Converter"; Filename: "{app}\VideoConverter.exe"
Name: "{autodesktop}\Video Converter"; Filename: "{app}\VideoConverter.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\VideoConverter.exe"; Description: "Launch Video Converter"; Flags: nowait postinstall skipifsilent

Unicode true
Target amd64-unicode
RequestExecutionLevel user
SetCompressor zlib
Name "Embercut"
BrandingText "Embercut   /   Windows x64"
!ifdef SOURCE
  OutFile "build\Embercut-Setup-x64.exe"
!else
  OutFile "..\Install-Embercut.exe"
!endif
InstallDir "$LOCALAPPDATA\Programs\Embercut"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Embercut"
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"
!define MUI_ICON "Embercut.ico"
!define MUI_UNICON "Embercut.ico"
!define MUI_WELCOMEPAGE_TITLE "Install Embercut for Windows"
!define MUI_WELCOMEPAGE_TEXT "Edit video, animate scenes and mix soundtracks on this PC.$\r$\n$\r$\nSetup installs Embercut for your account and downloads the runtime and studio media (about 6.2 GB). Allow 10 GB free, or 14 GB with extra music.$\r$\n$\r$\nClose any running copy of Embercut before continuing."
!define MUI_COMPONENTSPAGE_TEXT_TOP "Choose the library and shortcuts you want. Setup checks existing media before downloading missing packs."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Embercut.exe"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
ShowInstDetails show
ShowUninstDetails show
Var SourceDir
Var Mode

Function .onInit
  SetShellVarContext current
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\Embercut"
  !ifndef SOURCE
    IfFileExists "$EXEDIR\embercut.py" +3
    MessageBox MB_ICONSTOP "Extract the entire EmberCut ZIP, then run Install-Embercut.exe from the folder beside embercut.py." /SD IDOK
    Abort
  !endif
FunctionEnd

Section "Editor and studio media (6.2 GB download)" SEC_CORE
  SectionIn RO
  SetOutPath "$INSTDIR"
  File "build\Embercut.exe"
  SetOutPath "$INSTDIR\runtime"
  File "build\runtime\*.*"
  SetOutPath "$INSTDIR\windows\bin"
  File "build\*.dll"
  SetOutPath "$INSTDIR\library\window"
  File "build\compose.exe"
  SetOutPath "$INSTDIR\windows"
  File "install.py"
  File "start.py"
  File "dependencies.json"
  File "build\files.txt"
  File "build\examples.json"
  !ifdef SOURCE
    InitPluginsDir
    StrCpy $SourceDir "$PLUGINSDIR\source"
    SetOutPath "$SourceDir"
    File /r "${SOURCE}\*.*"
  !else
    StrCpy $SourceDir "$EXEDIR"
  !endif
  SetOutPath "$INSTDIR"
  StrCpy $Mode "standard"
SectionEnd

Section /o "Additional music and atmospheres (3.6 GB)" SEC_MUSIC
  StrCpy $Mode "all"
SectionEnd

Section "Desktop shortcut" SEC_DESKTOP
SectionEnd

Section -Install
  # /EDITORONLY is for automated testing with synthetic media.
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/EDITORONLY" $R1
  ${IfNot} ${Errors}
    StrCpy $Mode "editor"
  ${EndIf}
  DetailPrint "Installing and verifying Embercut. Please keep this window open."
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -B -X utf8 -u "$INSTDIR\windows\install.py" "$SourceDir" "$EXEDIR\downloads" "$Mode"'
  Pop $0
  ${If} $0 != "0"
    SetErrorLevel 1
    MessageBox MB_ICONSTOP "Embercut setup could not finish. See Details and $INSTDIR\setup-error.log. Check disk space and the connection, then run setup again." /SD IDOK
    Abort
  ${EndIf}
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\Embercut"
  CreateShortcut "$SMPROGRAMS\Embercut\Embercut.lnk" "$INSTDIR\Embercut.exe"
  CreateShortcut "$SMPROGRAMS\Embercut\Update Embercut.lnk" "$INSTDIR\runtime\python.exe" '-B -X utf8 "$INSTDIR\update.py" --pause' "$INSTDIR\Embercut.exe"
  CreateShortcut "$SMPROGRAMS\Embercut\Example projects.lnk" "$INSTDIR\WinterHearth"
  ${If} ${SectionIsSelected} ${SEC_DESKTOP}
    CreateShortcut "$DESKTOP\Embercut.lnk" "$INSTDIR\Embercut.exe"
  ${EndIf}
  WriteRegStr HKCU "${KEY}" "DisplayName" "Embercut"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\Embercut.exe"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  SetOutPath "$TEMP"
  DetailPrint "Checking installed files. Edited projects will be kept."
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -B -X utf8 -u "$INSTDIR\windows\install.py" --uninstall'
  Pop $0
  ${If} $0 != "0"
    SetErrorLevel 1
    MessageBox MB_ICONSTOP "Close Embercut and try again. See $INSTDIR\setup-error.log." /SD IDOK
    Abort
  ${EndIf}
  Delete "$DESKTOP\Embercut.lnk"
  Delete "$SMPROGRAMS\Embercut\Embercut.lnk"
  Delete "$SMPROGRAMS\Embercut\Update Embercut.lnk"
  Delete "$SMPROGRAMS\Embercut\Example projects.lnk"
  RMDir "$SMPROGRAMS\Embercut"
  DeleteRegKey HKCU "${KEY}"
  Delete "$INSTDIR\Embercut.exe"
  Delete "$INSTDIR\library\window\compose.exe"
  RMDir "$INSTDIR\library\window"
  RMDir "$INSTDIR\library"
  RMDir /r "$INSTDIR\.update"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\windows\bin"
  RMDir /r "$INSTDIR\windows\licenses"
  Delete "$INSTDIR\windows\install.py"
  Delete "$INSTDIR\windows\start.py"
  Delete "$INSTDIR\windows\files.txt"
  Delete "$INSTDIR\windows\examples.json"
  Delete "$INSTDIR\windows\dependencies.json"
  RMDir "$INSTDIR\windows"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd

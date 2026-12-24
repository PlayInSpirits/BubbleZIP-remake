Unicode true
RequestExecutionLevel admin
Name "BubbleZip 2.0.4 • Windows x64"
OutFile "../BubbleZip-Setup-Windows.exe"
SetCompressor zlib
ShowInstDetails show
!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Установка BubbleZip"
!define MUI_WELCOMEPAGE_TEXT "Мастер установит панель и фоновую службу Bubble. Если Sandboxie Plus не установлен, мастер добавит его вместе с драйвером. Будет включена фильтрация WFP для Sandboxie и настроены правила стандартных и дополнительных профилей и локальной оболочки T3.$\r$\n$\r$\nЗакройте панель BubbleZip и приложения, запущенные через неё или ярлыки Bubble. Остальные приложения можно оставить открытыми. Сохранённые профили остаются на компьютере. После установки перезагрузите Windows.$\r$\n$\r$\nТестовая версия. Защита от утечек на Windows не подтверждена."
!insertmacro MUI_PAGE_WELCOME
!define MUI_COMPONENTSPAGE_TEXT_TOP "Прямой доступ позволит приложениям и их агентам редактировать и удалять реальные файлы. Сетевые ограничения останутся включены."
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TEXT "Перезагрузите Windows, затем откройте BubbleZip через меню Пуск. Настройте профиль и выполните проверку Kill Switch. Служба запускается автоматически."
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "Russian"
Var SandboxStatus
Var QuietLog
Var TestOnly
Var AutoUpdate
Function .onInit
  ${IfNot} ${RunningX64}
    Abort
  ${EndIf}
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/CHECK" $1
  IfErrors done
  StrCpy $TestOnly "1"
  SetSilent silent
  done:
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  IfErrors endopts
  StrCpy $AutoUpdate "1"
  endopts:
FunctionEnd
Section "Панель, служба и Sandboxie Plus" Main
  SectionIn RO
  StrCpy $QuietLog ""
  IfSilent 0 +2
  StrCpy $QuietLog "--quiet"
  StrCpy $SandboxStatus "existing"
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=Sandboxie.exe" "build/Sandboxie.exe"
  SetOutPath "$PLUGINSDIR\app"
  File /r "build/app/*"
  ${If} $TestOnly == "1"
    nsExec::ExecToLog '"$OUTDIR\runtime\python.exe" -B "$OUTDIR\checkfiles.py"'
    Pop $0
    ${If} $0 != 0
      SetErrorLevel 9
      Quit
    ${EndIf}
    SetErrorLevel 0
    Quit
  ${EndIf}
  IfFileExists "$PROGRAMFILES64\Sandboxie-Plus\SbieIni.exe" ready
  DetailPrint "Установка Sandboxie Plus 1.19.2"
  StrCpy $SandboxStatus "installed"
  ExecWait '"$PLUGINSDIR\Sandboxie.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /DIR="$PROGRAMFILES64\Sandboxie-Plus"' $0
  IfFileExists "$PROGRAMFILES64\Sandboxie-Plus\SbieIni.exe" ready
  ExecWait '"$OUTDIR\runtime\pythonw.exe" -B "$OUTDIR\diagnostics.py" "error-$0" $QuietLog' $2
  MessageBox MB_ICONSTOP "Не удалось установить Sandboxie Plus. Код $0. Перезагрузите Windows и повторите установку." /SD IDOK
  SetErrorLevel 2
  Abort
  ready:
SectionEnd
Section /o "Прямая запись на все локальные диски" Disks
SectionEnd
Section -Install
  StrCpy $1 ""
  ${If} ${SectionIsSelected} ${Disks}
    StrCpy $1 "--disks"
  ${EndIf}
  ${If} $AutoUpdate == "1"
    StrCpy $1 "--update"
  ${EndIf}
  DetailPrint "Настройка сетевых правил и службы"
  DetailPrint "Журнал установки: $LOCALAPPDATA\BubbleZip\Logs"
  ClearErrors
  ExecWait '"$OUTDIR\runtime\pythonw.exe" -B "$OUTDIR\diagnostics.py" $SandboxStatus $1 $QuietLog' $0
  IfErrors launch_failed
  ${If} $0 != 0
    DetailPrint "Установка не завершена. Журнал: $LOCALAPPDATA\BubbleZip\Logs"
    SetErrorLevel 3
    Abort
  ${EndIf}
  Goto completed
  launch_failed:
    MessageBox MB_ICONSTOP "Не удалось запустить модуль установки BubbleZip." /SD IDOK
    SetErrorLevel 3
    Abort
  completed:
SectionEnd
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
!insertmacro MUI_DESCRIPTION_TEXT ${Main} "Панель BubbleZip, служба Bubble и драйвер Sandboxie Plus. Интернет для загрузки компонентов не нужен."
!insertmacro MUI_DESCRIPTION_TEXT ${Disks} "Разрешить доступ к реальным файлам на подключённых фиксированных дисках в рамках прав пользователя. Сетевые диски не включаются."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

# Сборка BubbleZIP 1.9

Готовые установщики доступны в [релизе 1.9](https://github.com/PlayInSpirits/BubbleZIP-remake/releases/tag/v1.9). Перед обновлением закройте BubbleZip и запущенные через него клиенты.

## Linux
```bash
cd Linux
bash makebundle.sh
./BubbleZip-Setup-Linux --check
```
Нужны GCC, zip, Bash и системные зависимости из установщика.

## Windows x64
Из `Windows` подготовьте закреплённый Python runtime:
```bash
bash runtime.sh
```
Затем в x64 Developer Command Prompt (Python 3.12, NSIS 3.11, MSVC и Windows SDK):
```bat
python build.py
```
Скрипт загружает закреплённый Sandboxie Plus и сверяет SHA-256. Можно указать заранее проверенный Sandboxie.exe. Кросс-сборка Linux: `MINGW_CC=x86_64-w64-mingw32-gcc python3 build.py /путь/к/Sandboxie.exe`. NSIS должен быть в PATH (при необходимости NSISDIR). Нативная установка Windows и работа WFP проверяются на Windows.

## macOS (Intel/Apple Silicon)
```sh
cd macOS
python3 build.py
```
При наличии приложенного актуального установщика скрипт повторно использует только его два Xray-бинарника с проверкой размеров и закреплённых SHA-256. Остальное пересобирается из текущих исходников. Старые установщики не нужны. При отсутствии текущего установщика builder загружает закреплённые официальные Xray-архивы и сверяет SHA-256. Выходной файл заменяется атомарно. Native Seatbelt/Finder/авторизация требуют Mac.

Для всех систем: контрольные суммы установщиков `SHA256-CHECKSUMS-v1.9.txt`. Встроенное автообновление проверяет GitHub Releases; индикатор загрузки показывает байты и процент, проверка и установка имеют статус с неопределённым прогрессом. Не публиковать автоматически.

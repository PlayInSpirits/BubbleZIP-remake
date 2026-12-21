#!/bin/bash
set -eu
cd "$(dirname "$0")/BubbleZip"
(cd app && find . -type f ! -path '*/__pycache__/*'|sort|xargs sha256sum)>SHA256SUMS
(cd ..; zip -Xqr -FS bundle.zip BubbleZip/{install.sh,uninstall.sh,README.txt,SHA256SUMS,app} -x '*__pycache__*')
gcc -Wall -O2 -s -no-pie -o ../BubbleZip-Setup-Linux ../setup.c
../BubbleZip-Setup-Linux --check

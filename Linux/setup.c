#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <errno.h>
__asm__(".section .rodata\n.global payload\npayload:\n.incbin \"../bundle.zip\"\n.global payload_end\npayload_end:\n.previous");
extern unsigned char payload[],payload_end[];
int main(int argc,char **argv){
  umask(077);
  char tmp[]="/tmp/bubblezip-XXXXXX";
  if(!mkdtemp(tmp)||chdir(tmp))return 1;
  FILE *f=fopen("package.zip","wb");
  if(!f||fwrite(payload,1,payload_end-payload,f)!=(size_t)(payload_end-payload)||fclose(f))return 1;
  execl("/bin/bash","bash","-c",
    "set -eu\n"
    "location=$PWD\n"
    "trap 'cd /; /usr/bin/python3 -c \"import shutil,sys;shutil.rmtree(sys.argv[1])\" \"$location\"' EXIT\n"
    "error(){ echo \"$1\" >&2; if command -v zenity >/dev/null; then zenity --error --text=\"$1\"; else notify-send BubbleZip \"$1\"; fi; exit 1; }\n"
    "if command -v unzip >/dev/null; then unzip -qo package.zip; elif [[ -x /usr/bin/python3 ]]; then /usr/bin/python3 -I -m zipfile -e package.zip .; else error 'Нужен unzip или Python 3'; fi\n"
    "cd BubbleZip; (cd app && sha256sum -c ../SHA256SUMS >/dev/null) || error 'Ошибка проверки файлов'\n"
    "if [[ $1 == --check ]]; then echo OK;exit;fi\n"
    "case $1 in --update) bash install.sh --no-open ;; --install) bash install.sh ;; --preflight) bash install.sh --preflight ;; *) bash install.sh --ask ;; esac\n",
    "BubbleZip",argc>1?argv[1]:"",NULL);
  return 1;
}

// Console forwarder for programs that cannot spawn a .cmd without a shell.
// Installed as agent-bin/{claude,codex,agy}.exe. It never leaves Sandboxie.
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#include <windows.h>
static WCHAR root[32768], line[32768], python[32768];
static STARTUPINFOW startup;
static PROCESS_INFORMATION child;
static DWORD n;

static void append(const WCHAR *text) {
    while (*text) {
        if (n >= ARRAYSIZE(line)-1) ExitProcess(1);
        line[n++] = *text++;
    }
    line[n] = 0;
}
void start(void) {
    DWORD k = GetModuleFileNameW(NULL, root, ARRAYSIZE(root));
    if (!k || k >= ARRAYSIZE(root)-40) ExitProcess(1);
    while (k && root[k-1] != L'\\') --k;
    if (k < 2) ExitProcess(1);
    WCHAR *name = root+k;
    root[--k] = 0;
    while (k && root[k-1] != L'\\') --k;
    if (!k) ExitProcess(1);
    root[k] = 0;
    lstrcpyW(python,root);
    lstrcatW(python,L"runtime\\python.exe");
    append(L"\""); append(python); append(L"\" -B \"");
    append(root); append(L"agent_route.py\" ");
    if (!lstrcmpiW(name,L"codex.exe")) append(L"codex");
    else if (!lstrcmpiW(name,L"claude.exe")) append(L"claude");
    else if (!lstrcmpiW(name,L"agy.exe")) append(L"agy");
    else ExitProcess(1);
    // Preserve the original argument string, including empty and quoted args.
    WCHAR *p = GetCommandLineW();
    BOOL quoted = FALSE;
    while (*p && (quoted || (*p != ' ' && *p != '\t'))) {
        if (*p == '"') quoted = !quoted;
        ++p;
    }
    append(p);
    startup.cb = sizeof(startup);
    if (!CreateProcessW(python, line, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &child))
        ExitProcess(1);
    CloseHandle(child.hThread);
    DWORD code = 1;
    if (WaitForSingleObject(child.hProcess, INFINITE)==WAIT_OBJECT_0)
        GetExitCodeProcess(child.hProcess,&code);
    CloseHandle(child.hProcess);
    ExitProcess(code);
}

#include <windows.h>
#include <wchar.h>
int WINAPI wWinMain(HINSTANCE h, HINSTANCE prev, PWSTR args, int show) {
    wchar_t root[32768], exe[32768];
    if (!GetModuleFileNameW(NULL, root, 32768)) return 1;
    *wcsrchr(root,L'\\')=0;
    swprintf(exe,32768,L"%ls\\runtime\\pythonw.exe",root);
    wchar_t cmd[]=L"pythonw.exe -E -s -B app\\server.py --windows";
    STARTUPINFOW si={sizeof(si)};
    PROCESS_INFORMATION pi;
    if (CreateProcessW(exe,cmd,NULL,NULL,FALSE,0,NULL,root,&si,&pi)) {
        WaitForSingleObject(pi.hProcess,INFINITE);
        DWORD code=1;
        GetExitCodeProcess(pi.hProcess,&code);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        if (!code) return 0;
    }
    MessageBoxW(NULL,L"FindIt could not start. Extract the whole ZIP to a short folder such as Downloads, then open FindIt again. If this is the NVIDIA edition, try the CPU edition.",L"FindIt",MB_OK|MB_ICONERROR);
    return 1;
}

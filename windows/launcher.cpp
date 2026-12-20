// Start the private interpreter in the GUI process and pass Unicode project
// paths verbatim. Never search PATH or the working directory for Python.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <string>
#include <vector>

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    std::wstring path(32768, L'\0');
    DWORD count = GetModuleFileNameW(nullptr, path.data(), DWORD(path.size()));
    if (!count || count >= path.size()) return 1;
    path.resize(count);
    auto dir = path.substr(0, path.rfind(L'\\'));
    auto lib = dir + L"\\runtime\\python313.dll";
    HMODULE python = LoadLibraryExW(lib.c_str(), nullptr,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    using PyMain = int (*)(int, wchar_t**);
    auto run = python ? reinterpret_cast<PyMain>(GetProcAddress(python, "Py_Main")) : nullptr;
    if (!run) {
        MessageBoxW(nullptr, L"Embercut could not load its runtime. Run Install-Embercut.exe again.",
                    L"Embercut", MB_OK | MB_ICONERROR);
        return 1;
    }
    int argc = 0;
    auto args = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!args) return 1;
    wchar_t noCache[] = L"-B", option[] = L"-X", utf8[] = L"utf8";
    auto entry = dir + L"\\windows\\start.py";
    std::vector<wchar_t*> argv = {path.data(), noCache, option, utf8, entry.data()};
    argv.insert(argv.end(), args + 1, args + argc);
    argv.push_back(nullptr);
    int result = run(int(argv.size() - 1), argv.data());
    LocalFree(args);
    return result;
}

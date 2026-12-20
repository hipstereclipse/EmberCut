#pragma once
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#undef near
#undef far

// Like -z,nodelete on Linux, keep the code of idle OpenMP workers mapped
// when FFmpeg drops a filter reference between clips.
inline int keep_filter_loaded() {
    HMODULE module;
    static const wchar_t marker[] = L"Embercut";
    return GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                              GET_MODULE_HANDLE_EX_FLAG_PIN, marker, &module) != 0;
}

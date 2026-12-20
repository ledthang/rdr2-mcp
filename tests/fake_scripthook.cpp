// Test double for the published ScriptHook callback ABI only. No game loaded.
#include <windows.h>

using Script = void (*)();
static Script registered = nullptr;

__declspec(dllexport) void scriptRegister(HMODULE, Script callback) { registered = callback; }
__declspec(dllexport) void scriptUnregister(HMODULE) { registered = nullptr; }
__declspec(dllexport) void scriptWait(DWORD ms) { Sleep(ms); }
__declspec(dllexport) void nativeInit(unsigned long long) {}
__declspec(dllexport) void nativePush64(unsigned long long) {}
__declspec(dllexport) unsigned long long* nativeCall() { return nullptr; }
extern "C" __declspec(dllexport) Script TestRegisteredScript() { return registered; }

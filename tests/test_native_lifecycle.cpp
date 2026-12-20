// Real Win32 loader, Winsock and worker threads against a benign SDK test double.
#include <winsock2.h>
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <string>

using Script = void (*)();
static Script callback = nullptr;

#define CHECK(expr) do { if (!(expr)) { \
    std::fprintf(stderr, "line %d: %s (Win32=%lu, WSA=%d)\n", __LINE__, #expr, \
                 GetLastError(), WSAGetLastError()); return 1; } } while (false)

static DWORD WINAPI RunCallback(void*) {
    callback();
    return 0;
}

static sockaddr_in Loopback(unsigned short port) {
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = htons(port);
    return addr;
}

static SOCKET Connect(unsigned short port) {
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return s;
    auto address = Loopback(port);
    if (connect(s, reinterpret_cast<sockaddr*>(&address), sizeof(address)) == 0) return s;
    closesocket(s);
    return INVALID_SOCKET;
}

static bool Ready(unsigned short port, bool expected) {
    const auto deadline = GetTickCount64() + 3000;
    do {
        const SOCKET client = Connect(port);
        const bool connected = client != INVALID_SOCKET;
        if (connected) closesocket(client);
        if (connected == expected) return true;
        Sleep(25);
    } while (GetTickCount64() < deadline);
    return false;
}

int wmain(int argc, wchar_t** argv) {
    CHECK(argc == 4);
    const std::wstring variant = argv[1];
    const std::string telemetry_token(64, 'a'), waypoint_token(64, 'b');
    CHECK(SetEnvironmentVariableA("RDR2_BRIDGE_TOKEN",
        variant == L"invalid-token" ? "invalid" : telemetry_token.c_str()));
    CHECK(SetEnvironmentVariableA("RDR2_WAYPOINT_TOKEN",
        variant == L"invalid-waypoint-token" ? "invalid" : waypoint_token.c_str()));
    const std::string http_token(64, 'c');
    CHECK(SetEnvironmentVariableA("RDR2_MCP_HTTP_TOKEN", http_token.c_str()));
    CHECK(SetEnvironmentVariableA("RDR2_ENABLE_WAYPOINTS", "1"));
    WSADATA ws{};
    CHECK(WSAStartup(MAKEWORD(2, 2), &ws) == 0);

    if (variant == L"no-hook") {
        const auto asi = LoadLibraryW(argv[3]);
        CHECK(asi);
        CHECK(Connect(28999) == INVALID_SOCKET);
        CHECK(Connect(29000) == INVALID_SOCKET);
        CHECK(FreeLibrary(asi));
        WSACleanup();
        return 0;
    }

    const auto sdk = LoadLibraryW(argv[2]);
    CHECK(sdk);
    const auto registered = reinterpret_cast<Script (*)()>(
        GetProcAddress(sdk, "TestRegisteredScript"));
    CHECK(registered);
    const auto asi = LoadLibraryW(argv[3]);
    CHECK(asi);
    callback = registered();
    CHECK(callback);
    CHECK(Connect(29000) == INVALID_SOCKET);
    CHECK(Connect(28999) == INVALID_SOCKET);  // DLL attach never starts a worker.
    if (variant == L"before-callback") {
        CHECK(FreeLibrary(asi));
        CHECK(!registered());
        CHECK(FreeLibrary(sdk));
        WSACleanup();
        return 0;
    }
    const auto stop = reinterpret_cast<void (*)()>(GetProcAddress(asi, "Rdr2McpRequestStop"));
    CHECK(stop);
    if (variant == L"stop-before-callback") stop();

    SOCKET conflict = INVALID_SOCKET;
    if (variant == L"port-in-use" || variant == L"waypoint-port-in-use") {
        conflict = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        CHECK(conflict != INVALID_SOCKET);
        const int exclusive = 1;
        CHECK(setsockopt(conflict, SOL_SOCKET, SO_EXCLUSIVEADDRUSE,
                         reinterpret_cast<const char*>(&exclusive), sizeof(exclusive)) == 0);
        auto addr = Loopback(variant == L"port-in-use" ? 28999 : 29000);
        CHECK(bind(conflict, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) == 0);
    }

    const auto run = CreateThread(nullptr, 0, RunCallback, nullptr, 0, nullptr);
    CHECK(run);
    if (variant == L"stop-during-startup") {
        stop();
        CHECK(WaitForSingleObject(run, 2500) == WAIT_OBJECT_0);
        CHECK(Connect(28999) == INVALID_SOCKET);
        CHECK(Connect(29000) == INVALID_SOCKET);
    } else if (variant == L"waypoint-port-in-use" || variant == L"invalid-waypoint-token") {
        CHECK(Ready(28999, true));
        // Allow the callback to attempt optional GPS startup; its failure must
        // not bring down telemetry. No game natives are needed by this test.
        Sleep(600);
        CHECK(Connect(29000) == INVALID_SOCKET);
        CHECK(Ready(28999, true));
        stop();
        CHECK(WaitForSingleObject(run, 2500) == WAIT_OBJECT_0);
        CHECK(Connect(28999) == INVALID_SOCKET);
        CHECK(Connect(29000) == INVALID_SOCKET);
    } else if (variant == L"process-exit") {
        CHECK(Ready(28999, true));
        CHECK(Ready(29000, true));
        // Exercise DLL_PROCESS_DETACH during process termination with live workers.
        // CTest timeout catches a loader-lock deadlock; process owns cleanup.
        return 0;
    } else if (variant == L"slow-client-stop") {
        CHECK(Ready(28999, true));
        CHECK(Ready(29000, true));
        SOCKET telemetry = Connect(28999);
        SOCKET waypoint = Connect(29000);
        CHECK(telemetry != INVALID_SOCKET && waypoint != INVALID_SOCKET);
        CHECK(send(telemetry, "GET ", 4, 0) == 4);
        CHECK(send(waypoint, "R", 1, 0) == 1);
        Sleep(50);
        // Dropping the caller's module reference after activation must not
        // leave either worker or the registered script pointing into unmapped code.
        CHECK(FreeLibrary(asi));
        HMODULE pinned = nullptr;
        CHECK(GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                                 GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                                 reinterpret_cast<LPCWSTR>(stop), &pinned));
        CHECK(pinned == asi);
        stop();
        stop();  // idempotent
        CHECK(WaitForSingleObject(run, 2500) == WAIT_OBJECT_0);
        // The callback now drains workers before returning (normal case).
        // Do not poll for later cleanup, which could conceal detached workers.
        CHECK(Connect(28999) == INVALID_SOCKET);
        CHECK(Connect(29000) == INVALID_SOCKET);
        closesocket(telemetry);
        closesocket(waypoint);
    } else {
        CHECK(WaitForSingleObject(run, 2500) == WAIT_OBJECT_0);
        CHECK(Connect(28999) == INVALID_SOCKET);
        CHECK(Connect(29000) == INVALID_SOCKET);
        if (variant == L"stop-before-callback") {
            CHECK(FreeLibrary(asi)); // never pinned before the callback activated
            CHECK(!registered());
            CHECK(FreeLibrary(sdk));
        }
    }
    if (conflict != INVALID_SOCKET) closesocket(conflict);
    CloseHandle(run);
    WSACleanup();
    return 0;
}

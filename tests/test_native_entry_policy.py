from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "mod_asi" / "src" / "main.cpp"


class TestNativeEntryPolicy(unittest.TestCase):
    def test_script_registration_does_not_patch_executable(self):
        code = SOURCE.read_text(encoding="utf-8")
        for name in ("VirtualProtect", "FlushInstructionCache", "HookedScriptWait"):
            with self.subTest(name=name):
                self.assertNotIn(name, code)
        attach = code.split("case DLL_PROCESS_ATTACH:", 1)[1].split("case DLL_PROCESS_DETACH:", 1)[0]
        self.assertIn("if (ResolveScriptHook())", attach)
        self.assertIn("fn_scriptRegister(hModule, ScriptMain);", attach)
        self.assertNotIn("CreateThread", attach)

    def test_loader_lock_never_drains_threads_or_sockets(self):
        code = SOURCE.read_text(encoding="utf-8")
        entry = code.split("BOOL APIENTRY DllMain", 1)[1]
        for name in ("CreateThread", "WaitForSingleObject", "closesocket", "WSACleanup"):
            with self.subTest(name=name):
                self.assertNotIn(name, entry)
        self.assertIn("if (!reserved && fn_scriptUnregister", entry)
        self.assertNotIn("g_listen_sock", code)

    def test_callback_drains_workers_without_blocking_game_thread(self):
        code = SOURCE.read_text(encoding="utf-8")
        drain = code.split("static void DrainWorkers(", 1)[1].split("static void ScriptMain()", 1)[0]
        self.assertIn("WaitForSingleObject(worker, 0)", drain)
        self.assertIn("fn_scriptWait(25)", drain)
        self.assertIn("GetTickCount64() >= deadline", drain)
        self.assertNotIn("TerminateThread", code)
        callback = code.split("static void ScriptMain()", 1)[1].split("static bool ResolveScriptHook()", 1)[0]
        self.assertIn("GET_MODULE_HANDLE_EX_FLAG_PIN", callback)
        self.assertIn("DrainWorkers(worker, waypoint_worker)", callback)

    def test_missing_player_origin_is_not_published_as_zero(self):
        code = SOURCE.read_text(encoding="utf-8")
        tick = code.split("static void TickTelemetryOnce()", 1)[1]
        origin = tick.split("float px = NAN, py = NAN, pz = NAN;", 1)[1].split("NearbyAnimalsJson(", 1)[0]
        self.assertIn("if (!nearby::valid({px, py, pz}))", origin)
        self.assertIn('PublishStorySnapshot("null");', origin)
        self.assertIn("InterlockedExchange(&g_inTick, 0);", origin)
        self.assertIn("return;", origin)
        for coordinate in ("px", "py", "pz"):
            self.assertNotIn(coordinate + " = 0", origin)

    def test_diagnostic_invalidation_precedes_new_identity_publication(self):
        code = SOURCE.read_text(encoding="utf-8")
        tick = code.split("static void TickTelemetryOnce()", 1)[1]
        clear = tick.index('g_diagnostic_cache.track(identity)')
        core = tick.index('PublishStorySnapshot(accepted ? local_buf')
        probe = tick.index('SampleDiagnostics(identity)')
        self.assertLess(clear, core)
        self.assertLess(core, probe)
        native = code.split("static void SampleDiagnostics(", 1)[1].split("static void ResetNearbyAnimals", 1)[0]
        self.assertIn("g_diagnostic_cache.accepts(ReadStoryIdentity())", native)
        self.assertIn('PublishDiagnosticSnapshot(accepted ? payload : "null");', native)

    def test_ledger_identifies_host_executable_before_reading_version(self):
        code = SOURCE.read_text(encoding="utf-8")
        resolver = code.split("static void ResolveGameFileVersion()", 1)[1].split("static void PublishDiagnosticSnapshot", 1)[0]
        self.assertLess(resolver.index('L"RDR2.exe"'), resolver.index("GetFileVersionInfoSizeW"))
        self.assertIn("version->dwSignature", resolver)

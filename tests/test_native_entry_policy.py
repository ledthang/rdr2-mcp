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

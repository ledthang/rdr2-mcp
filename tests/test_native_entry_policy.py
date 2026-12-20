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

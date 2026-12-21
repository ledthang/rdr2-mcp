"""
RDR2 Live Telemetry Bridge
Connects to a running Red Dead Redemption 2 instance via:
1. ScriptHook HTTP Telemetry (when RDR2_MCP_Bridge.asi is active on localhost:28999)
2. Windows process and window metadata (no telemetry fallback in MCP status)
"""

from world_zones import resolve_world_zones

import ctypes
from typing import Dict, Any, Optional, Tuple

from telemetry_http import fetch_status
from telemetry_state import TelemetryReader
from inventory_changes import InventoryChanges
from horse_catalog import enrich_horse
from snapshot_store import SnapshotRecorder

from locations import nearest_locations


DEFAULT_HTTP_PORT = 28999
RDR2_PROCESS_NAME = "RDR2.exe"
RDR2_WINDOW_TITLE = "Red Dead Redemption 2"

WEAPON_HASH_FALLBACK: Dict[str, str] = {
    "0xF6687C5A": "Binoculars",
}

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

def _nearest_landmark(x: float, y: float) -> Optional[Dict[str, Any]]:
    """Return an explicitly unverified nearest XY candidate, if available."""
    try:
        candidates = nearest_locations(x, y, limit=1)
    except (OSError, ValueError):
        return None
    return candidates[0] if candidates else None


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long)
    ]


class RDR2Bridge:
    def __init__(self, port: int = DEFAULT_HTTP_PORT):
        self.port = port
        self._telemetry = TelemetryReader(lambda: fetch_status(self.port))
        self._inventory_changes = InventoryChanges()
        self._snapshot_recorder = SnapshotRecorder.from_env()
        self.last_known_pid = None
        self.last_known_hwnd = None

    @property
    def snapshot_recording_configured(self) -> bool:
        """Report opt-in configuration only; never probe storage or expose its path."""
        return self._snapshot_recorder.store is not None

    def _enrich_telemetry(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Decode zone hashes, weapon fallback hashes, and nearest landmark."""
        enrich_horse(data.get("horse"))
        player = data.get("player")
        world = data.get("world")
        if isinstance(player, dict):
            active_wep = player.get("active_weapon")
            if isinstance(active_wep, str) and active_wep in WEAPON_HASH_FALLBACK:
                player["active_weapon"] = WEAPON_HASH_FALLBACK[active_wep]
        if isinstance(world, dict):
            from weather import describe_weather, describe_status_effects
            world.update(resolve_world_zones(world))
            world["weather"] = describe_weather(world.get("weather_transition"))
            world["status_effects"] = describe_status_effects(world)
            coords = player.get("coords") if isinstance(player, dict) else None
            if isinstance(coords, dict) and "x" in coords and "y" in coords:
                world["nearest_landmark"] = _nearest_landmark(coords["x"], coords["y"])
                if isinstance(player, dict):
                    player["region"] = world["district"] or world["state"]
                    if world["town"]:
                        player["town"] = world["town"]
        return data

    def find_game_process(self) -> Optional[Dict[str, Any]]:
        """Locate RDR2.exe via Windows Toolhelp snapshot."""
        TH32CS_SNAPPROCESS = 0x00000002

        class PROCESSENTRY32(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_ulong),
                ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", ctypes.c_ulong),
                ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong),
                ("szExeFile", ctypes.c_char * 260)
            ]

        h_snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if h_snap == -1:
            return None

        pe = PROCESSENTRY32()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32)

        if not kernel32.Process32First(h_snap, ctypes.byref(pe)):
            kernel32.CloseHandle(h_snap)
            return None

        found_proc = None
        while True:
            exe_name = pe.szExeFile.decode("latin1", errors="ignore")
            if exe_name.lower() == RDR2_PROCESS_NAME.lower():
                found_proc = {
                    "pid": int(pe.th32ProcessID),
                    "name": exe_name,
                    "threads": int(pe.cntThreads)
                }
                break
            if not kernel32.Process32Next(h_snap, ctypes.byref(pe)):
                break

        kernel32.CloseHandle(h_snap)
        if found_proc:
            self.last_known_pid = found_proc["pid"]
        return found_proc

    def find_game_window(self) -> Optional[int]:
        """Find the main game window handle (HWND)."""
        hwnd = user32.FindWindowW(None, RDR2_WINDOW_TITLE)
        if hwnd and hwnd != 0:
            self.last_known_hwnd = hwnd
            return hwnd
        
        # Fallback enum windows if exact title differs
        target_hwnd = []
        target_pid = self.last_known_pid

        def enum_cb(h, _):
            if user32.IsWindowVisible(h):
                pid = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                if target_pid and pid.value == target_pid:
                    target_hwnd.append(h)
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        if target_hwnd:
            self.last_known_hwnd = target_hwnd[0]
            return target_hwnd[0]
        return None

    def get_window_rect(self, hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        """Get window client dimensions (left, top, width, height)."""
        rect = RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            return (rect.left, rect.top, w, h)
        return None

    def get_full_status(self, *, checkpoint=False) -> Dict[str, Any]:
        """Return process state and fresh, authenticated telemetry only."""
        proc = self.find_game_process()
        if not proc:
            health, _ = self._telemetry.disconnected()
            if checkpoint:
                return {"state": "fresh_story_snapshot_required"}
            self._inventory_changes.observe(health, None)
            return {
                "running": False,
                "message": "Red Dead Redemption 2 is not currently running.",
                "bridge_mode": "offline",
                "telemetry_health": health,
            }
        hwnd = self.find_game_window() if not checkpoint else None
        rect = self.get_window_rect(hwnd) if hwnd else None
        health, telemetry = self._telemetry.read()
        if telemetry is not None and not health.get("producer_id", "").startswith(f"{proc['pid']}-"):
            health, telemetry = self._telemetry.disconnected()
        if checkpoint:
            return (self._snapshot_recorder.capture_checkpoint(health, telemetry)
                    if telemetry is not None else {"state": "fresh_story_snapshot_required"})
        if telemetry is not None:
            self._snapshot_recorder.observe(health, telemetry)
        changes = self._inventory_changes.observe(health, telemetry.get("player") if telemetry else None)
        result = {
            "inventory_changes": changes,
            "running": True,
            "bridge_mode": "native_scripthook" if telemetry is not None else "process_win32",
            "process": proc,
            "window": {
                "hwnd": hwnd,
                "resolution": f"{rect[2]}x{rect[3]}" if rect else "unknown",
            },
            "telemetry_health": health,
        }
        if telemetry is not None:
            result["telemetry"] = self._enrich_telemetry(telemetry)
        else:
            result["note"] = "No fresh, authenticated telemetry. Check the matching ASI build and bridge token."
        return result

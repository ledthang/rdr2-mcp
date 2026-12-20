"""
RDR2 Live Telemetry Bridge
Connects to a running Red Dead Redemption 2 instance via:
1. ScriptHook HTTP Telemetry (when RDR2_MCP_Bridge.asi is active on localhost:28999)
2. Windows Process & Window Manager (Win32 API fallback for live capture, status, and input injection)
"""

import os
import sys
import math
import time
import json
import struct
import ctypes
from typing import Dict, Any, Optional, Tuple
from pathlib import Path

from telemetry_http import fetch_status


DEFAULT_HTTP_PORT = 28999
RDR2_PROCESS_NAME = "RDR2.exe"
RDR2_WINDOW_TITLE = "Red Dead Redemption 2"

STATE_NAMES: Dict[int, str] = {
    0xF2D2E4A4: "Ambarino",
    0x00A55D60: "Lemoyne",
    0xB32957A3: "New Hanover",
    0x4A4BFEE7: "West Elizabeth",
    0xB5AA074D: "Upper West Elizabeth",
    0x8A606F74: "Lower West Elizabeth",
    0x79E6A26B: "New Austin",
}

TOWN_NAMES: Dict[int, str] = {
    0x1B6880B3: "Valentine",
    0x197DEE02: "Strawberry",
    0xE3CDCF62: "Emerald Ranch",
    0x79FF6291: "Rhodes",
    0xD25EC74F: "Saint Denis",
    0x00704B67: "Annesburg",
    0x7EBD16BD: "Van Horn",
    0x3EC4B1F5: "Blackwater",
    0xCBFCD82E: "Wallace Station",
    0x91A7512E: "Cornwall Kerosene & Tar",
}

DISTRICT_NAMES: Dict[int, str] = {
    0x07D4FF5F: "The Heartlands",
    0x3108C492: "Big Valley",
    0x6D67801E: "Cumberland Forest",
    0x62162401: "Grizzlies West",
    0xF8D68DC1: "Grizzlies East",
    0xCC7C3314: "Scarlett Meadows",
    0x78BFE1AC: "Bayou Nwa",
    0x4DFA0B50: "Bluewater Marsh",
    0x0AA5F25D: "Roanoke Ridge",
    0x6467EF09: "Tall Trees",
    0x1C68EA97: "Great Plains",
}

WEAPON_HASH_FALLBACK: Dict[str, str] = {
    "0xF6687C5A": "Binoculars",
}

LANDMARKS: Dict[str, Dict[str, Any]] = {
    "horseshoe overlook": {"name": "Horseshoe Overlook", "x": -100.0, "y": -40.0, "z": 95.0, "region": "The Heartlands"},
    "calibans seat": {"name": "Caliban's Seat (Jack Hall Map 1 Treasure)", "x": -175.0, "y": 360.0, "z": 115.0, "region": "The Heartlands"},
    "cotorra springs": {"name": "Cotorra Springs (Jack Hall Map 2 Treasure)", "x": 240.46, "y": 1968.31, "z": 206.57, "region": "Grizzlies East"},
    "ocreaghs run island": {"name": "O'Creagh's Run Island (Jack Hall Map 3 - 2 Gold Bars)", "x": 1822.5, "y": 1690.4, "z": 252.1, "region": "Grizzlies East"},
    "cairn lake cabin": {"name": "Cairn Lake Cabin (Poisonous Trail Map 1)", "x": -1329.0, "y": 2407.0, "z": 310.5, "region": "Grizzlies West"},
    "face rock": {"name": "Face Rock (Poisonous Trail Map 2)", "x": 1075.0, "y": -655.0, "z": 82.0, "region": "Scarlett Meadows"},
    "valentine": {"name": "Valentine", "x": -180.0, "y": 600.0, "z": 110.0, "region": "The Heartlands"},
    "limpany": {"name": "Limpany", "x": -350.0, "y": -220.0, "z": 80.0, "region": "The Heartlands"},
    "emerald ranch": {"name": "Emerald Ranch", "x": 1200.0, "y": 250.0, "z": 85.0, "region": "The Heartlands"},
    "emerald ranch fence": {"name": "Emerald Ranch Fence (Seamus)", "x": 1417.82, "y": 268.03, "z": 89.62, "region": "The Heartlands"},
    "lake isabella": {"name": "Lake Isabella", "x": -1400.0, "y": 1400.0, "z": 300.0, "region": "Grizzlies West"},
    "strawberry": {"name": "Strawberry", "x": -1750.0, "y": -400.0, "z": 160.0, "region": "Big Valley"},
    "rhodes": {"name": "Rhodes", "x": 1250.0, "y": -1300.0, "z": 70.0, "region": "Scarlett Meadows"},
    "rhodes fence": {"name": "Rhodes Fence", "x": 1322.80, "y": -1142.75, "z": 81.80, "region": "Scarlett Meadows"},
    "rhodes gunsmith": {"name": "Rhodes Gunsmith (Free Lancaster Repeater)", "x": 1328.0, "y": -1322.0, "z": 77.8, "region": "Scarlett Meadows"},
    "legendary fox": {"name": "Legendary Fox (Mattock Pond East Slope)", "x": 1345.0, "y": -1035.0, "z": 76.0, "region": "Scarlett Meadows"},
    "bolger glade": {"name": "Bolger Glade", "x": 1365.0, "y": -1870.0, "z": 62.0, "region": "Scarlett Meadows"},
    "old harry fen panther": {"name": "Old Harry Fen Panther Woods", "x": 1418.0, "y": -2135.0, "z": 52.0, "region": "Scarlett Meadows"},
    "panther": {"name": "Old Harry Fen Panther Woods", "x": 1418.0, "y": -2135.0, "z": 52.0, "region": "Scarlett Meadows"},
    "iguana island": {"name": "Iguana Island Crossing (Clemens Point)", "x": 685.0, "y": -1260.0, "z": 42.5, "region": "Scarlett Meadows"},
    "saint denis": {"name": "Saint Denis", "x": 2500.0, "y": -1200.0, "z": 45.0, "region": "Bayou Nwa"},
    "saint denis fence": {"name": "Saint Denis Fence", "x": 2849.29, "y": -1203.05, "z": 47.69, "region": "Bayou Nwa"},
    "saint denis trapper": {"name": "Saint Denis Trapper", "x": 2831.33, "y": -1227.62, "z": 47.65, "region": "Bayou Nwa"},
    "van horn fence": {"name": "Van Horn Fence", "x": 2983.45, "y": 430.15, "z": 51.18, "region": "Roanoke Ridge"},
    "big valley trapper": {"name": "Big Valley Trapper", "x": -2838.72, "y": 130.93, "z": 184.12, "region": "Big Valley"},
    "big valley cougar": {"name": "Big Valley Cougar Spawn", "x": -2750.0, "y": -50.0, "z": 155.0, "region": "Big Valley"},
    "lake owanjila": {"name": "Lake Owanjila (Beaver Shore)", "x": -2615.0, "y": -385.0, "z": 147.0, "region": "Big Valley"},
    "beaver": {"name": "Lake Owanjila (Beaver Shore)", "x": -2615.0, "y": -385.0, "z": 147.0, "region": "Big Valley"},
    "riggs station trapper": {"name": "Riggs Station Trapper", "x": -1003.0, "y": -547.0, "z": 99.0, "region": "Big Valley"},
    "roanoke ridge trapper": {"name": "Roanoke Ridge Trapper", "x": 2340.0, "y": 1580.0, "z": 200.0, "region": "Roanoke Ridge"},
    "annesburg cougar": {"name": "Annesburg North Cougar Spawn", "x": 2880.0, "y": 1620.0, "z": 102.0, "region": "Roanoke Ridge"},
    "tall trees trapper": {"name": "Tall Trees Trapper", "x": -1990.0, "y": -1860.0, "z": 75.0, "region": "Tall Trees"},
    "clear": {"name": "Clear Waypoint", "x": 0.0, "y": 0.0, "z": 0.0, "region": "None"},
    "off": {"name": "Clear Waypoint", "x": 0.0, "y": 0.0, "z": 0.0, "region": "None"},
}

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
gdi32 = ctypes.windll.gdi32

_k32_mem = ctypes.WinDLL("kernel32", use_last_error=True)
_k32_mem.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
_k32_mem.OpenProcess.restype = ctypes.c_void_p
_k32_mem.CloseHandle.argtypes = [ctypes.c_void_p]
_k32_mem.CloseHandle.restype = ctypes.c_int
_k32_mem.ReadProcessMemory.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
]
_k32_mem.ReadProcessMemory.restype = ctypes.c_int
_k32_mem.WriteProcessMemory.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
]
_k32_mem.WriteProcessMemory.restype = ctypes.c_int
_k32_mem.CreateToolhelp32Snapshot.argtypes = [ctypes.c_ulong, ctypes.c_ulong]
_k32_mem.CreateToolhelp32Snapshot.restype = ctypes.c_void_p

ASI_MODULE_NAME = "rdr2_mcp_bridge.asi"
ASI_DEFAULT_BASE = 0x6F360000
ASI_RVA_JSON_BUF = 0x9010
ASI_RVA_WP_X = 0x11164
ASI_RVA_WP_Y = 0x11168
ASI_RVA_PENDING_WP = 0x11170
ASI_RVA_WP_Z = 0x11174


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("th32ModuleID", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("GlblcntUsage", ctypes.c_ulong),
        ("ProccntUsage", ctypes.c_ulong),
        ("modBaseAddr", ctypes.c_void_p),
        ("modBaseSize", ctypes.c_ulong),
        ("hModule", ctypes.c_void_p),
        ("szModule", ctypes.c_wchar * 256),
        ("szExePath", ctypes.c_wchar * 260),
    ]


_k32_mem.Module32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MODULEENTRY32W)]
_k32_mem.Module32FirstW.restype = ctypes.c_int
_k32_mem.Module32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MODULEENTRY32W)]
_k32_mem.Module32NextW.restype = ctypes.c_int


def _decode_zone_hash(hash_val: Any, mapping: Dict[int, str]) -> Optional[str]:
    """Decode a 32-bit unsigned RDR2 zone hash into a readable name."""
    if not hash_val:
        return None
    try:
        h = int(hash_val, 16) if isinstance(hash_val, str) else int(hash_val)
    except (ValueError, TypeError):
        return str(hash_val)
    if h == 0:
        return None
    return mapping.get(h, f"0x{h:08X}")


def _nearest_landmark(x: float, y: float) -> Optional[Dict[str, Any]]:
    """Find the closest named RDR2 landmark using Euclidean XY distance."""
    best_key = None
    best_dist = float("inf")
    for key, lm in LANDMARKS.items():
        if lm["x"] == 0.0 and lm["y"] == 0.0:
            continue
        dist = math.hypot(x - lm["x"], y - lm["y"])
        if dist < best_dist:
            best_dist = dist
            best_key = key
    if best_key is None:
        return None
    lm = LANDMARKS[best_key]
    return {
        "key": best_key,
        "name": lm["name"],
        "region": lm["region"],
        "distance_m": round(best_dist, 1),
    }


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
        self.last_known_pid = None
        self.last_known_hwnd = None
        self._rva_cache: Dict[Tuple[int, int], Dict[str, int]] = {}

    def _read_proc_bytes(self, h_proc: Any, addr: int, size: int) -> Optional[bytes]:
        buf = ctypes.create_string_buffer(size)
        bytes_read = ctypes.c_size_t(0)
        ok = _k32_mem.ReadProcessMemory(
            h_proc,
            ctypes.c_void_p(addr),
            buf,
            size,
            ctypes.byref(bytes_read),
        )
        if not ok or bytes_read.value < size:
            return None
        return buf.raw[:size]

    def _resolve_bridge_rvas(self, h_proc: Any, pid: int, base: int) -> Dict[str, int]:
        """Resolve exported symbol RVAs from the loaded RDR2_MCP_Bridge.asi PE Export Directory,
        falling back to legacy hardcoded RVAs for older pre-export builds."""
        cache_key = (pid, base)
        if cache_key in self._rva_cache:
            return self._rva_cache[cache_key]

        rvas = {
            "g_json_buf": ASI_RVA_JSON_BUF,
            "g_wp_x": ASI_RVA_WP_X,
            "g_wp_y": ASI_RVA_WP_Y,
            "g_wp_z": ASI_RVA_WP_Z,
            "g_pending_wp": ASI_RVA_PENDING_WP,
        }
        try:
            hdr = self._read_proc_bytes(h_proc, base, 0x1000)
            if hdr and hdr[:2] == b"MZ":
                pe_off = struct.unpack_from("<I", hdr, 0x3C)[0]
                if pe_off + 0x100 <= len(hdr) and hdr[pe_off:pe_off + 4] == b"PE\x00\x00":
                    opt_off = pe_off + 24
                    magic = struct.unpack_from("<H", hdr, opt_off)[0]
                    dd_off = opt_off + (112 if magic == 0x20B else 96)
                    exp_rva, exp_size = struct.unpack_from("<II", hdr, dd_off)
                    if exp_rva and exp_size:
                        exp_dir = self._read_proc_bytes(h_proc, base + exp_rva, 40)
                        if exp_dir:
                            num_names, = struct.unpack_from("<I", exp_dir, 24)
                            addr_rva, name_rva, ord_rva = struct.unpack_from("<III", exp_dir, 28)
                            if 0 < num_names <= 2048:
                                names_tbl = self._read_proc_bytes(h_proc, base + name_rva, num_names * 4)
                                ords_tbl = self._read_proc_bytes(h_proc, base + ord_rva, num_names * 2)
                                if names_tbl and ords_tbl:
                                    wanted = set(rvas.keys())
                                    found: Dict[str, int] = {}
                                    for i in range(num_names):
                                        nrva = struct.unpack_from("<I", names_tbl, i * 4)[0]
                                        raw_name = self._read_proc_bytes(h_proc, base + nrva, 32)
                                        if not raw_name:
                                            continue
                                        nul = raw_name.find(b"\x00")
                                        sym = (raw_name[:nul] if nul != -1 else raw_name).decode("ascii", errors="ignore")
                                        if sym in wanted:
                                            ord_idx = struct.unpack_from("<H", ords_tbl, i * 2)[0]
                                            frva_bytes = self._read_proc_bytes(h_proc, base + addr_rva + ord_idx * 4, 4)
                                            if frva_bytes:
                                                found[sym] = struct.unpack("<I", frva_bytes)[0]
                                    if found:
                                        rvas.update(found)
        except Exception:
            pass

        self._rva_cache[cache_key] = rvas
        return rvas

    def _enrich_telemetry(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Decode zone hashes, weapon fallback hashes, and nearest landmark."""
        player = data.get("player")
        world = data.get("world")
        if isinstance(player, dict):
            active_wep = player.get("active_weapon")
            if isinstance(active_wep, str) and active_wep in WEAPON_HASH_FALLBACK:
                player["active_weapon"] = WEAPON_HASH_FALLBACK[active_wep]
        if isinstance(world, dict):
            world["state"] = _decode_zone_hash(world.get("state_hash"), STATE_NAMES)
            world["town"] = _decode_zone_hash(world.get("town_hash"), TOWN_NAMES)
            world["district"] = _decode_zone_hash(world.get("district_hash"), DISTRICT_NAMES)
            coords = player.get("coords") if isinstance(player, dict) else None
            if isinstance(coords, dict) and "x" in coords and "y" in coords:
                world["nearest_landmark"] = _nearest_landmark(float(coords["x"]), float(coords["y"]))
                if isinstance(player, dict):
                    player["region"] = world["district"] or world["state"]
                    if world["town"]:
                        player["town"] = world["town"]
        return data

    def check_http_bridge(self) -> Optional[Dict[str, Any]]:
        """Read an authenticated status snapshot over loopback."""
        data = fetch_status(self.port)
        return self._enrich_telemetry(data) if data is not None else None

    def _find_bridge_module_base(self, pid: int) -> int:
        """Locate RDR2_MCP_Bridge.asi base address in target process, or fall back to default."""
        TH32CS_SNAPMODULE = 0x00000008
        TH32CS_SNAPMODULE32 = 0x00000010
        h_snap = _k32_mem.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
        if not h_snap or h_snap == -1 or h_snap == ctypes.c_void_p(-1).value:
            return ASI_DEFAULT_BASE
        try:
            me = MODULEENTRY32W()
            me.dwSize = ctypes.sizeof(MODULEENTRY32W)
            if _k32_mem.Module32FirstW(h_snap, ctypes.byref(me)):
                while True:
                    if me.szModule.lower() == ASI_MODULE_NAME:
                        return int(me.modBaseAddr or ASI_DEFAULT_BASE)
                    if not _k32_mem.Module32NextW(h_snap, ctypes.byref(me)):
                        break
        finally:
            _k32_mem.CloseHandle(h_snap)
        return ASI_DEFAULT_BASE

    def check_memory_bridge(self, pid: Optional[int] = None) -> Optional[Dict[str, Any]]:
        """Read live ScriptHook telemetry directly from RDR2_MCP_Bridge.asi memory."""
        if not pid:
            proc = self.find_game_process()
            if not proc:
                return None
            pid = proc["pid"]

        PROCESS_VM_READ = 0x0010
        h_proc = _k32_mem.OpenProcess(PROCESS_VM_READ, 0, pid)
        if not h_proc:
            return None
        try:
            base = self._find_bridge_module_base(pid)
            rvas = self._resolve_bridge_rvas(h_proc, pid, base)
            buf = ctypes.create_string_buffer(16384)
            bytes_read = ctypes.c_size_t(0)
            ok = _k32_mem.ReadProcessMemory(
                h_proc,
                ctypes.c_void_p(base + rvas["g_json_buf"]),
                buf,
                16384,
                ctypes.byref(bytes_read),
            )
            if not ok or bytes_read.value == 0:
                return None
            raw_bytes = buf.raw
            nul = raw_bytes.find(b"\x00")
            if nul != -1:
                raw_bytes = raw_bytes[:nul]
            text = raw_bytes.decode("utf-8", errors="ignore").strip()
            if not text.startswith("{"):
                return None
            data = json.loads(text)
            if isinstance(data, dict) and data.get("bridge_active"):
                return self._enrich_telemetry(data)
        except Exception:
            return None
        finally:
            _k32_mem.CloseHandle(h_proc)
        return None

    def set_waypoint_memory(self, x: float, y: float, z: float = 0.0) -> Dict[str, Any]:
        """Write waypoint coordinates directly into RDR2_MCP_Bridge.asi memory."""
        proc = self.find_game_process()
        if not proc:
            return {"success": False, "error": "RDR2.exe process not running."}
        pid = proc["pid"]

        PROCESS_VM_OPERATION = 0x0008
        PROCESS_VM_READ = 0x0010
        PROCESS_VM_WRITE = 0x0020
        h_proc = _k32_mem.OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, 0, pid)
        if not h_proc:
            err = ctypes.get_last_error()
            return {"success": False, "error": f"OpenProcess failed (Win32 error {err})."}

        try:
            base = self._find_bridge_module_base(pid)
            rvas = self._resolve_bridge_rvas(h_proc, pid, base)
            written = ctypes.c_size_t(0)
            writes = [
                (base + rvas["g_wp_x"], struct.pack("<f", float(x))),
                (base + rvas["g_wp_y"], struct.pack("<f", float(y))),
                (base + rvas["g_wp_z"], struct.pack("<f", float(z))),
                (base + rvas["g_pending_wp"], struct.pack("<i", 1)),
            ]
            for addr, payload in writes:
                c_buf = ctypes.create_string_buffer(payload, len(payload))
                ok = _k32_mem.WriteProcessMemory(
                    h_proc,
                    ctypes.c_void_p(addr),
                    c_buf,
                    len(payload),
                    ctypes.byref(written),
                )
                if not ok or written.value != len(payload):
                    err = ctypes.get_last_error()
                    return {"success": False, "error": f"WriteProcessMemory failed at {hex(addr)} (Win32 error {err})."}

            # Verify ScriptMain picks up g_pending_wp (resets to 0) within ~0.5s
            consumed = False
            pending_buf = ctypes.create_string_buffer(4)
            bytes_read = ctypes.c_size_t(0)
            for _ in range(10):
                time.sleep(0.06)
                if _k32_mem.ReadProcessMemory(
                    h_proc,
                    ctypes.c_void_p(base + rvas["g_pending_wp"]),
                    pending_buf,
                    4,
                    ctypes.byref(bytes_read),
                ) and bytes_read.value == 4:
                    val = struct.unpack("<i", pending_buf.raw)[0]
                    if val == 0:
                        consumed = True
                        break

            return {
                "success": True,
                "module_base": hex(base),
                "consumed_by_script": consumed,
                "detail": "ScriptMain consumed waypoint" if consumed else "queued (waiting for script tick)",
            }
        finally:
            _k32_mem.CloseHandle(h_proc)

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
        user32.Enu…10609 tokens truncated…"},
    {5,  9, "ACW_HUNT_RANK_09_POSSUM"},
    {5, 10, "ACW_HUNT_RANK_10_PANTHER"},
    // 6: Sharpshooter
    {6,  1, "ACW_SHOT_RANK_01_FLYING"},
    {6,  2, "ACW_SHOT_RANK_02_ANIMALS"},
    {6,  3, "ACW_SHOT_RANK_03_TRAIN"},
    {6,  4, "ACW_SHOT_RANK_04_TOMAHAWK"},
    {6,  5, "ACW_SHOT_RANK_05_SWITCHING"},
    {6,  6, "ACW_SHOT_RANK_06_SCOPEDRIFLE"},
    {6,  7, "ACW_SHOT_RANK_07_HEADSHOTS"},
    {6,  8, "ACW_SHOT_RANK_08_DISARM"},
    {6,  9, "ACW_SHOT_RANK_09_DISARM"},
    {6, 10, "ACW_SHOT_RANK_10_SNIPERRIFLE"},
    // 7: Survivalist
    {7,  1, "ACW_SURV_RANK_01_BLUEGILL"},
    {7,  2, "ACW_SURV_RANK_02_CARCASSDONATION"},
    {7,  3, "ACW_SURV_RANK_03_VARMINTRIFLE"},
    {7,  4, "ACW_SURV_RANK_04_DYNAMITEARROW"},
    {7,  4, "ACW_SURV_RANK_04_FIREARROW"},
    {7,  4, "ACW_SURV_RANK_04_IMPROVEDARROW"},
    {7,  4, "ACW_SURV_RANK_04_POISONARROW"},
    {7,  4, "ACW_SURV_RANK_04_SMALLGAMEARROW"},
    {7,  5, "ACW_SURV_RANK_05_FISHINGRIVERBOAT"},
    {7,  5, "ACW_SURV_RANK_05_FISHINGTRACKS"},
    {7,  6, "ACW_SURV_RANK_06_SCAVENGERKILL"},
    {7,  7, "ACW_SURV_RANK_07_SMALLGAME"},
    {7,  8, "ACW_SURV_RANK_08_HOMINGTOMAHAWK"},
    {7,  8, "ACW_SURV_RANK_08_IMPROVEDTOMAHAWK"},
    {7,  8, "ACW_SURV_RANK_08_VOLATILEDYNAMITE"},
    {7,  8, "ACW_SURV_RANK_08_VOLATILEFIREBOTTLE"},
    {7,  9, "ACW_SURV_RANK_09_HEAVYFISHCAUGHT"},
    {7, 10, "ACW_SURV_RANK_10_BLUEGILL"},
    {7, 10, "ACW_SURV_RANK_10_BULLHEADCATFISH"},
    {7, 10, "ACW_SURV_RANK_10_CHAINPICKEREL"},
    {7, 10, "ACW_SURV_RANK_10_CHANNELCATFISH"},
    {7, 10, "ACW_SURV_RANK_10_LAKESTURGEON"},
    {7, 10, "ACW_SURV_RANK_10_LARGEMOUTHBASS"},
    {7, 10, "ACW_SURV_RANK_10_LONGNOSEGAR"},
    {7, 10, "ACW_SURV_RANK_10_MUSKIE"},
    {7, 10, "ACW_SURV_RANK_10_NORTHERNPIKE"},
    {7, 10, "ACW_SURV_RANK_10_PERCH"},
    {7, 10, "ACW_SURV_RANK_10_REDFINPICKEREL"},
    {7, 10, "ACW_SURV_RANK_10_ROCKBASS"},
    {7, 10, "ACW_SURV_RANK_10_SMALLMOUTHBASS"},
    {7, 10, "ACW_SURV_RANK_10_SOCKEYESALMON"},
    {7, 10, "ACW_SURV_RANK_10_STEELHEADTROUT"},
    // 8: Weapons Expert
    {8,  1, "ACW_WEAP_RANK_01_KNIFEKILLS"},
    {8,  2, "ACW_WEAP_RANK_02_THROWINGKNIFE"},
    {8,  3, "ACW_WEAP_RANK_03_TOMAHAWK"},
    {8,  4, "ACW_WEAP_RANK_04_SHOTGUNCRAFTEDAMMO"},
    {8,  5, "ACW_WEAP_RANK_05_MOUNTED"},
    {8,  6, "ACW_WEAP_RANK_06_DYNAMITE"},
    {8,  7, "ACW_WEAP_RANK_07_TOMAHAWK"},
    {8,  8, "ACW_WEAP_RANK_08_SIDEARM"},
    {8,  9, "ACW_WEAP_RANK_09_BOW"},
    {8, 10, "ACW_WEAP_RANK_10_BEAR"}
};

static int ReadGlobalInt(int globalId) {
    if (!fn_getGlobalPtr) return -1;
    UINT64* ptr = fn_getGlobalPtr(globalId);
    if (!ptr) return -1;
    return (int)(int64_t)(*ptr);
}

static void BuildCampUpgradesJson(char* out_buf, size_t out_size) {
    // Verified from RDR2 1491.50 camp_horseshoeoverlook.ysc (Global_40.f_4283.f_313..f_322)
    // Raw script values are 1-based (1 = base/unpurchased, 2 = Tier 1, 3 = Tier 2, 4 = Tier 3)
    const int BASE = 40 + 4283;
    int raw_chickens = ReadGlobalInt(BASE + 313);
    int raw_boat     = ReadGlobalInt(BASE + 314);
    int raw_leather  = ReadGlobalInt(BASE + 315);
    int raw_prov     = ReadGlobalInt(BASE + 318);
    int raw_med      = ReadGlobalInt(BASE + 319);
    int raw_ammo     = ReadGlobalInt(BASE + 320);
    int raw_lodging  = ReadGlobalInt(BASE + 321);
    int raw_horse    = ReadGlobalInt(BASE + 322);

    auto to_level = [](int raw, int max_lvl) -> int {
        if (raw <= 1) return 0;
        int lvl = raw - 1;
        return lvl > max_lvl ? max_lvl : lvl;
    };

    snprintf(out_buf, out_size,
        "{"
        "\"available\":%s,"
        "\"lodging\":{\"level\":%d,\"max_level\":3,\"raw\":%d},"
        "\"provisions\":{\"level\":%d,\"max_level\":3,\"raw\":%d},"
        "\"medicine\":{\"level\":%d,\"max_level\":3,\"raw\":%d},"
        "\"munitions\":{\"level\":%d,\"max_level\":3,\"raw\":%d},"
        "\"leather_working_tools\":{\"level\":%d,\"max_level\":1,\"raw\":%d},"
        "\"horse_station\":{\"level\":%d,\"max_level\":1,\"raw\":%d},"
        "\"chicken_coop\":{\"level\":%d,\"max_level\":1,\"raw\":%d},"
        "\"boat\":{\"level\":%d,\"max_level\":1,\"raw\":%d}"
        "}",
        (fn_getGlobalPtr != nullptr && raw_lodging >= 0) ? "true" : "false",
        to_level(raw_lodging, 3), raw_lodging,
        to_level(raw_prov, 3), raw_prov,
        to_level(raw_med, 3), raw_med,
        to_level(raw_ammo, 3), raw_ammo,
        to_level(raw_leather, 1), raw_leather,
        to_level(raw_horse, 1), raw_horse,
        to_level(raw_chickens, 1), raw_chickens,
        to_level(raw_boat, 1), raw_boat
    );
}

struct TrinketQuery {
    const char* key;
    const char* item_id;
};

static const TrinketQuery TRINKETS_TABLE[] = {
    // 6 Talismans
    {"alligator_tooth_talisman", "PROVISION_TALISMAN_ALLIGATOR_TOOTH"},
    {"bear_claw_talisman",       "PROVISION_TALISMAN_BEAR_CLAW"},
    {"bison_horn_talisman",      "PROVISION_TALISMAN_BUFFALO_HORN"},
    {"boar_tusk_talisman",       "PROVISION_TALISMAN_BOAR_TUSK"},
    {"raven_claw_talisman",      "PROVISION_TALISMAN_RAVEN_CLAW"},
    {"eagle_talon_talisman",     "PROVISION_TALISMAN_EAGLE_TALON"},
    // 13 Craftable Legendary Animal Trinkets
    {"beaver_tooth_trinket",       "PROVISION_TRINKET_BEAVER_TOOTH"},
    {"buck_antler_trinket",        "PROVISION_TRINKET_BUCK_ANTLER"},
    {"cougar_fang_trinket",        "PROVISION_TRINKET_COUGAR_FANG"},
    {"coyote_fang_trinket",        "PROVISION_TRINKET_COYOTE_FANG"},
    {"elk_antler_trinket",         "PROVISION_TRINKET_ELK_ANTLER"},
    {"fox_claw_trinket",           "PROVISION_TRINKET_FOX_CLAW"},
    {"lion_paw_trinket",           "PROVISION_TRINKET_LION_PAW"},
    {"moose_antler_trinket",       "PROVISION_TRINKET_MOOSE_ANTLER"},
    {"panther_eye_trinket",        "PROVISION_TRINKET_PANTHER_EYE"},
    {"pronghorn_horn_trinket",     "PROVISION_TRINKET_PRONGHORN_ANTLER"},
    {"ram_horn_trinket",           "PROVISION_TRINKET_RAM_HORN"},
    {"tatanka_bison_horn_trinket", "PROVISION_TRINKET_BISON_HORN"},
    {"wolf_heart_trinket",         "PROVISION_TRINKET_WOLF_HEART"},
    // 6 World-Found / Quest Trinkets
    {"cat_eye_trinket",      "PROVISION_TRINKET_CAT_EYE"},
    {"crow_beak_trinket",    "PROVISION_TRINKET_CROW_BEAK"},
    {"hawk_talon_trinket",   "PROVISION_TRINKET_HAWK_TALON"},
    {"owl_feather_trinket",  "PROVISION_TRINKET_OWL_FEATHER"},
    {"shark_tooth_trinket",  "PROVISION_TRINKET_SHARK_TOOTH"},
    {"turtle_shell_trinket", "PROVISION_TRINKET_TURTLE_SHELL"}
};

static const TrinketQuery TALISMAN_INGREDIENTS_TABLE[] = {
    {"silver_chain_bracelet",       "PROVISION_BRACELET_SILVER"},
    {"quartz_chunk",                "PROVISION_RC_QUARTZ_CHUNK"},
    {"gold_jointed_bracelet",       "PROVISION_BRACELET_GOLD"},
    {"vintage_civil_war_handcuffs", "PROVISION_CC_VINTAGE_HANDCUFFS"},
    {"abalone_shell_fragment",      "PROVISION_RS_ABALONE_SHELL_FRAGMENT"},
    {"silver_earring",              "PROVISION_EARRING_SILVER"},
    {"gold_earring",                "PROVISION_EARRING_GOLD"},
    {"cobalt_petrified_wood",       "PROVISION_RF_WOOD_COBALT"},
    {"old_brass_compass",           "PROVISION_TH_ANTIQUE_BRASS_COMPASS"}
};

static void BuildTrinketsJson(int inv_id, char* out_buf, size_t out_size) {
    int pos = snprintf(out_buf, out_size, "{\"owned\":{");
    size_t t_count = sizeof(TRINKETS_TABLE) / sizeof(TRINKETS_TABLE[0]);
    for (size_t i = 0; i < t_count && pos < (int)out_size - 96; ++i) {
        int qty = call_int_3(0xE787F05DFC977BDEULL, (UINT64)inv_id, (UINT64)joaat(TRINKETS_TABLE[i].item_id), 0);
        pos += snprintf(out_buf + pos, out_size - pos, "%s\"%s\":%d", i == 0 ? "" : ",", TRINKETS_TABLE[i].key, qty);
    }
    pos += snprintf(out_buf + pos, out_size - pos, "},\"ingredients\":{");
    size_t ing_count = sizeof(TALISMAN_INGREDIENTS_TABLE) / sizeof(TALISMAN_INGREDIENTS_TABLE[0]);
    for (size_t i = 0; i < ing_count && pos < (int)out_size - 64; ++i) {
        int qty = call_int_3(0xE787F05DFC977BDEULL, (UINT64)inv_id, (UINT64)joaat(TALISMAN_INGREDIENTS_TABLE[i].item_id), 0);
        pos += snprintf(out_buf + pos, out_size - pos, "%s\"%s\":%d", i == 0 ? "" : ",", TALISMAN_INGREDIENTS_TABLE[i].key, qty);
    }
    snprintf(out_buf + pos, out_size - pos, "}}");
}

static void BuildChallengesJson(char* out_buf, size_t out_size) {
    int pos = snprintf(out_buf, out_size, "{");
    size_t cat_count = sizeof(CHALLENGE_CATEGORIES) / sizeof(CHALLENGE_CATEGORIES[0]);
    size_t goal_count = sizeof(CHALLENGE_GOALS) / sizeof(CHALLENGE_GOALS[0]);

    for (size_t c = 0; c < cat_count && pos < (int)out_size - 256; ++c) {
        uint32_t chal_hash = joaat(CHALLENGE_CATEGORIES[c].root_id);
        int completed = call_int_1(0x58CB53DB63F84DE9ULL, (UINT64)chal_hash); // STATS::CHAL_GET_NUM_RANKS_COMPLETED
        int max_ranks = call_int_1(0x58CB53DB63F84DEAULL, (UINT64)chal_hash); // STATS::CHAL_GET_MAX_RANKS
        if (max_ranks <= 0) max_ranks = 10;
        if (completed < 0) completed = 0;
        if (completed > max_ranks) completed = max_ranks;
        int active_rank = (completed < max_ranks) ? (completed + 1) : 0;

        pos += snprintf(out_buf + pos, out_size - pos,
                        "%s\"%s\":{\"ranks_completed\":%d,\"max_ranks\":%d,\"active_rank\":%d,\"goals\":[",
                        c == 0 ? "" : ",",
                        CHALLENGE_CATEGORIES[c].key,
                        completed, max_ranks, active_rank);

        if (active_rank > 0) {
            int first_g = 1;
            for (size_t g = 0; g < goal_count && pos < (int)out_size - 160; ++g) {
                if (CHALLENGE_GOALS[g].cat_idx == c && CHALLENGE_GOALS[g].rank == active_rank) {
                    uint32_t goal_hash = joaat(CHALLENGE_GOALS[g].goal_id);
                    int prog = call_int_2(0x808712E428F697B8ULL, (UINT64)chal_hash, (UINT64)goal_hash); // CHAL_ACHIEVEMENT_GET_PROGRESS_INT
                    int is_comp = call_int_2(0x77B97A827739D434ULL, (UINT64)chal_hash, (UINT64)goal_hash); // CHAL_ACHIEVEMENT_IS_COMPLETE
                    int is_act = call_int_2(0x04DAC3929796EB87ULL, (UINT64)chal_hash, (UINT64)goal_hash); // CHAL_IS_GOAL_ACTIVE
                    pos += snprintf(out_buf + pos, out_size - pos,
                                    "%s{\"id\":\"%s\",\"progress\":%d,\"complete\":%s,\"active\":%s}",
                                    first_g ? "" : ",",
                                    CHALLENGE_GOALS[g].goal_id,
                                    prog,
                                    is_comp ? "true" : "false",
                                    is_act ? "true" : "false");
                    first_g = 0;
                }
            }
        }
        pos += snprintf(out_buf + pos, out_size - pos, "]}");
    }
    snprintf(out_buf + pos, out_size - pos, "}");
}

static const char* LookupWeaponName(uint32_t hash) {
    if (hash == 0 || hash == 0xA2719263U) return "Unarmed";
    size_t count = sizeof(WEAPONS_TABLE) / sizeof(WEAPONS_TABLE[0]);
    for (size_t i = 0; i < count; ++i) {
        if (WEAPONS_TABLE[i].hash == hash) return WEAPONS_TABLE[i].name;
    }
    return nullptr;
}

static bool SendAll(SOCKET client, const char* data, int count) {
    while (count > 0) {
        int sent = send(client, data, count, 0);
        if (sent <= 0) return false;
        data += sent;
        count -= sent;
    }
    return true;
}

static void ServeTelemetry(SOCKET client, std::string_view host, std::string_view token) {
    char request[bridge_http::max_request] = {};
    size_t used = 0;
    const ULONGLONG deadline = GetTickCount64() + 500;
    int status = 431;
    while (used < sizeof(request)) {
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline) return;
        const DWORD remaining = static_cast<DWORD>(deadline - now);
        if (setsockopt(client, SOL_SOCKET, SO_RCVTIMEO,
                       reinterpret_cast<const char*>(&remaining), sizeof(remaining)) != 0) return;
        const int n = recv(client, request + used, static_cast<int>(sizeof(request) - used), 0);
        if (n <= 0) return;
        used += n;
        const std::string_view view(request, used);
        if (view.find("\r\n\r\n") != view.npos) {
            status = bridge_http::authorize(view, host, token);
            break;
        }
    }
    char body[sizeof(g_json_buf)];
    const char* reason = nullptr;
    switch (status) {
    case 200:
        reason = "OK";
        EnterCriticalSection(&g_cs);
        snprintf(body, sizeof(body), "%s", g_json_buf);
        LeaveCriticalSection(&g_cs);
        break;
    case 403: reason = "Forbidden"; break;
    case 404: reason = "Not Found"; break;
    case 431: reason = "Request Header Fields Too Large"; break;
    default: reason = "Bad Request"; break;
    }
    if (status != 200) snprintf(body, sizeof(body), "{\"error\":\"Request rejected\"}");
    const DWORD write_timeout = 500;
    if (setsockopt(client, SOL_SOCKET, SO_SNDTIMEO,
                   reinterpret_cast<const char*>(&write_timeout), sizeof(write_timeout)) != 0) return;
    char header[256];
    const int body_len = static_cast<int>(strlen(body));
    const int size = snprintf(header, sizeof(header),
        "HTTP/1.1 %d %s\r\nContent-Type: application/json\r\n"
        "Cache-Control: no-store\r\nContent-Length: %d\r\nConnection: close\r\n\r\n",
        status, reason, body_len);
    if (size > 0 && size < static_cast<int>(sizeof(header)) && SendAll(client, header, size)) {
        SendAll(client, body, body_len);
    }
}

static DWORD WINAPI HttpServerThread(LPVOID) {
    char token[bridge_http::token_size + 1]{};
    const auto token_len = GetEnvironmentVariableA("RDR2_BRIDGE_TOKEN", token, sizeof(token));
    if (token_len != bridge_http::token_size || !bridge_http::valid_token(token)) return 1;
    char host[32];
    snprintf(host, sizeof(host), "127.0.0.1:%u", static_cast<unsigned>(SERVER_PORT));
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return 1;

    SOCKET listen_sock = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (listen_sock == INVALID_SOCKET) {
        WSACleanup();
        return 1;
    }
    int opt = 1;
    if (setsockopt(listen_sock, SOL_SOCKET, SO_EXCLUSIVEADDRUSE,
                   reinterpret_cast<const char*>(&opt), sizeof(opt)) != 0) {
        closesocket(listen_sock);
        WSACleanup();
        return 1;
    }
    g_listen_sock = listen_sock;

    sockaddr_in server_addr;
    memset(&server_addr, 0, sizeof(server_addr));
    server_addr.sin_family = AF_INET;
    server_addr.sin_addr.s_addr = inet_addr("127.0.0.1");
    server_addr.sin_port = htons(SERVER_PORT);

    if (bind(listen_sock, (sockaddr*)&server_addr, sizeof(server_addr)) == SOCKET_ERROR) {
        closesocket(listen_sock);
        g_listen_sock = INVALID_SOCKET;
        WSACleanup();
        return 1;
    }

    if (listen(listen_sock, 8) == SOCKET_ERROR) {
        closesocket(listen_sock);
        g_listen_sock = INVALID_SOCKET;
        WSACleanup();
        return 1;
    }

    while (g_running) {
        fd_set read_fds;
        FD_ZERO(&read_fds);
        FD_SET(listen_sock, &read_fds);

        timeval tv;
        tv.tv_sec = 0;
        tv.tv_usec = 500000;
        int sel = select(0, &read_fds, nullptr, nullptr, &tv);
        if (!g_running) break;
        if (sel > 0 && FD_ISSET(listen_sock, &read_fds)) {
            SOCKET client_sock = accept(listen_sock, nullptr, nullptr);
            if (client_sock != INVALID_SOCKET) {
                ServeTelemetry(client_sock, host, token);
                closesocket(client_sock);
            }
        }
    }

    if (g_listen_sock != INVALID_SOCKET) {
        closesocket(g_listen_sock);
        g_listen_sock = INVALID_SOCKET;
    }
    WSACleanup();
    return 0;
}

static void ClearGpsMultiRoute() {
    // MAP::SET_GPS_MULTI_ROUTE_RENDER(0)
    fn_nativeInit(0x4426D65E029A4DC0ULL);
    fn_nativePush64(0);
    fn_nativeCall();

    // MAP::CLEAR_GPS_MULTI_ROUTE()
    fn_nativeInit(0x9E0AB9AAEE87CE28ULL);
    fn_nativeCall();

    g_gps_route_active = false;
    g_gps_refresh_ticks = 0;
}

static void ApplyGpsMultiRoute() {
    fn_nativeInit(0x9E0AB9AAEE87CE28ULL); // MAP::CLEAR_GPS_MULTI_ROUTE
    fn_nativeCall();

    fn_nativeInit(0x3D3D15AF7BCAAF83ULL); // MAP::START_GPS_MULTI_ROUTE
    fn_nativePush64((UINT64)joaat("COLOR_WAYPOINT"));
    fn_nativePush64(1);
    fn_nativePush64(1);
    fn_nativeCall();

    fn_nativeInit(0x64C59DD6834FA942ULL); // MAP::ADD_POINT_TO_GPS_MULTI_ROUTE
    fn_nativePush64(pack_float(g_wp_x));
    fn_nativePush64(pack_float(g_wp_y));
    fn_nativePush64(pack_float(g_wp_z));
    fn_nativePush64(0);
    fn_nativeCall();

    fn_nativeInit(0x4426D65E029A4DC0ULL); // MAP::SET_GPS_MULTI_ROUTE_RENDER
    fn_nativePush64(1);
    fn_nativeCall();
}

static bool ProcessPendingWaypoint() {
    if (InterlockedCompareExchange(&g_pending_wp, 0, 1) == 1) {
        ClearGpsMultiRoute();

        // MAP::SET_WAYPOINT_OFF()
        fn_nativeInit(0xFA8C41E8020D3439ULL);
        fn_nativeCall();

        if (fabsf(g_wp_x) < 0.01f && fabsf(g_wp_y) < 0.01f) {
            return false;
        }

        ApplyGpsMultiRoute();

        g_gps_route_active = true;
        g_gps_refresh_ticks = 0;
        return true;
    }
    return false;
}

static void TickTelemetryOnce() {
    if (InterlockedCompareExchange(&g_inTick, 1, 0) != 0) return;

    bool just_set_wp = ProcessPendingWaypoint();

    int playerId = call_int_0(0x217E9DC48139933DULL);      // PLAYER::PLAYER_ID
    int playerPed = call_int_0(0x096275889B8E0EE0ULL);     // PLAYER::PLAYER_PED_ID

    static char local_buf[16384];
    if (!playerPed || !call_int_1(0xD42BD6EB2E0F1677ULL, (UINT64)playerPed)) {
        snprintf(local_buf, sizeof(local_buf),
                 "{\"bridge_active\":true,\"in_game\":false,\"message\":\"Player ped not active yet (loading/menu)\"}");
    } else {
            float px = 0.0f, py = 0.0f, pz = 0.0f;
            call_vec3_3(0xA86D5F069399F44DULL, (UINT64)playerPed, 1, 1, &px, &py, &pz); // GET_ENTITY_COORDS
            float heading = call_float_1(0xC230DD956E2F5507ULL, (UINT64)playerPed);      // GET_ENTITY_HEADING
            int health = call_int_1(0x82368787EA73C0F7ULL, (UINT64)playerPed);           // GET_ENTITY_HEALTH
            int max_health = call_int_2(0x15D757606D170C3CULL, (UINT64)playerPed, 0);    // GET_ENTITY_MAX_HEALTH

            int health_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)playerPed, 0);   // _GET_ATTRIBUTE_CORE_VALUE
            int stamina_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)playerPed, 1);
            int dead_eye_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)playerPed, 2);

            int health_rank = call_int_2(0xA4C8E23E29040DE0ULL, (UINT64)playerPed, 0);   // GET_ATTRIBUTE_RANK
            int stamina_rank = call_int_2(0xA4C8E23E29040DE0ULL, (UINT64)playerPed, 1);
            int dead_eye_rank = call_int_2(0xA4C8E23E29040DE0ULL, (UINT64)playerPed, 2);

            int cash_cents = call_int_0(0x0C02DABFA3B98176ULL);                          // _MONEY_GET_CASH_BALANCE
            int bounty_cents = call_int_1(0x54310AAB97B92816ULL, (UINT64)playerId);      // LAW::GET_BOUNTY
            int wanted_level = call_int_1(0xABC532F9098BFD9DULL, (UINT64)playerId);      // GET_PLAYER_WANTED_LEVEL

            int hours = call_int_0(0xC82CF208C2B19199ULL);                               // GET_CLOCK_HOURS
            int minutes = call_int_0(0x4E162231B823DBBFULL);                             // GET_CLOCK_MINUTES
            float temp_c = call_float_3f(0xB98B78C3768AF6E0ULL, px, py, pz);             // _GET_TEMPERATURE_AT_COORDS

            uint32_t state_hash = call_zone_at_coords(px, py, pz, 0);
            uint32_t town_hash = call_zone_at_coords(px, py, pz, 1);
            uint32_t district_hash = call_zone_at_coords(px, py, pz, 10);

            int wp_active = call_int_0(0x202B1BBFC6AB5EE4ULL);                           // IS_WAYPOINT_ACTIVE
            float wpx = 0.0f, wpy = 0.0f, wpz = 0.0f;
            if (wp_active) {
                call_vec3_0(0x29B30D07C3F7873BULL, &wpx, &wpy, &wpz);                    // _GET_WAYPOINT_COORDS
            }
            if (g_gps_route_active && !just_set_wp) {
                float dx_wp = px - g_wp_x, dy_wp = py - g_wp_y;
                if (wp_active != 0 || sqrtf(dx_wp * dx_wp + dy_wp * dy_wp) < 45.0f) {
                    ClearGpsMultiRoute();
                } else if (++g_gps_refresh_ticks >= 15) {
                    g_gps_refresh_ticks = 0;
                    ApplyGpsMultiRoute();
                }
            }

            // Horse telemetry
            int on_mount = call_int_1(0x460BC76A0E10655EULL, (UINT64)playerPed);         // IS_PED_ON_MOUNT
            int mount = call_int_1(0xE7E11B8DCBED1058ULL, (UINT64)playerPed);            // GET_MOUNT
            if (!mount || !call_int_1(0xD42BD6EB2E0F1677ULL, (UINT64)mount)) {
                mount = call_int_1(0x4C8B59171957BCF7ULL, (UINT64)playerPed);            // _GET_LAST_MOUNT
            }
            if (!mount || !call_int_1(0xD42BD6EB2E0F1677ULL, (UINT64)mount)) {
                mount = call_int_1(0xF49F14462F0AE27CULL, (UINT64)playerId);             // GET_MOUNT_OWNED_BY_PLAYER
            }

            int has_horse = (mount && call_int_1(0xD42BD6EB2E0F1677ULL, (UINT64)mount)) ? 1 : 0;
            float hx = 0.0f, hy = 0.0f, hz = 0.0f, h_dist = 0.0f;
            int h_health = 0, h_max_health = 0, h_health_core = 0, h_stamina_core = 0, h_bonding = 0;
            uint32_t h_model = 0;
            if (has_horse) {
                call_vec3_3(0xA86D5F069399F44DULL, (UINT64)mount, 1, 1, &hx, &hy, &hz);
                float dx = px - hx, dy = py - hy, dz = pz - hz;
                h_dist = sqrtf(dx * dx + dy * dy + dz * dz);
                h_health = call_int_1(0x82368787EA73C0F7ULL, (UINT64)mount);
                h_max_health = call_int_2(0x15D757606D170C3CULL, (UINT64)mount, 0);
                h_health_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)mount, 0);
                h_stamina_core = call_int_2(0x36731AC041289BB1ULL, (UINT64)mount, 1);
                h_bonding = call_int_2(0xA4C8E23E29040DE0ULL, (UINT64)mount, 7);         // PA_BONDING = 7
                h_model = call_u32_1(0xDA76A9F39210D365ULL, (UINT64)mount);              // GET_ENTITY_MODEL
            }

            // Active weapon
            uint32_t cur_weapon_hash = 0;
            call_int_5(0x3A87E44BB9A01D54ULL, (UINT64)playerPed, (UINT64)&cur_weapon_hash, 1, 0, 0);
            const char* cur_wep_name = LookupWeaponName(cur_weapon_hash);
            char cur_wep_buf[64];
            if (cur_wep_name) {
                snprintf(cur_wep_buf, sizeof(cur_wep_buf), "%s", cur_wep_name);
            } else {
                snprintf(cur_wep_buf, sizeof(cur_wep_buf), "0x%08X", cur_weapon_hash);
            }

            // Build weapons JSON array
            char weapons_json[2048];
            int wpos = snprintf(weapons_json, sizeof(weapons_json), "[");
            size_t wep_count = sizeof(WEAPONS_TABLE) / sizeof(WEAPONS_TABLE[0]);
            int first_w = 1;
            for (size_t i = 0; i < wep_count && wpos < (int)sizeof(weapons_json) - 128; ++i) {
                int has_w = call_int_4(0x8DECB02F88F428BCULL, (UINT64)playerPed, (UINT64)WEAPONS_TABLE[i].hash, 0, 0);
                if (has_w) {
                    int ammo = call_int_2(0x015A522136D7F951ULL, (UINT64)playerPed, (UINT64)WEAPONS_TABLE[i].hash);
                    wpos += snprintf(weapons_json + wpos, sizeof(weapons_json) - wpos,
                                     "%s{\"name\":\"%s\",\"hash\":\"0x%08X\",\"ammo\":%d}",
                                     first_w ? "" : ",", WEAPONS_TABLE[i].name, WEAPONS_TABLE[i].hash, ammo);
                    first_w = 0;
                }
            }
            snprintf(weapons_json + wpos, sizeof(weapons_json) - wpos, "]");

            // Arrow ammo breakdown
            char arrows_json[512];
            int apos = snprintf(arrows_json, sizeof(arrows_json), "{");
            size_t arr_count = sizeof(ARROW_TYPES) / sizeof(ARROW_TYPES[0]);
            for (size_t i = 0; i < arr_count && apos < (int)sizeof(arrows_json) - 64; ++i) {
                int cnt = call_int_2(0x39D22031557946C1ULL, (UINT64)playerPed, (UINT64)joaat(ARROW_TYPES[i]));
                apos += snprintf(arrows_json + apos, sizeof(arrows_json) - apos,
                                 "%s\"%s\":%d", i == 0 ? "" : ",", ARROW_TYPES[i], cnt);
            }
            snprintf(arrows_json + apos, sizeof(arrows_json) - apos, "}");

            // Inventory / Satchel items & Trinkets
            int inv_id = call_int_1(0x13D234A2A3F66E63ULL, (UINT64)playerPed);
            if (inv_id <= 0) inv_id = 1; // INVENTORY_SP_PLAYER fallback

            char inv_json[2048];
            int ipos = snprintf(inv_json, sizeof(inv_json), "{");
            size_t inv_count = sizeof(INVENTORY_TABLE) / sizeof(INVENTORY_TABLE[0]);
            for (size_t i = 0; i < inv_count && ipos < (int)sizeof(inv_json) - 64; ++i) {
                int qty = call_int_3(0xE787F05DFC977BDEULL, (UINT64)inv_id, (UINT64)joaat(INVENTORY_TABLE[i].item_id), 0);
                ipos += snprintf(inv_json + ipos, sizeof(inv_json) - ipos,
                                 "%s\"%s\":%d", i == 0 ? "" : ",", INVENTORY_TABLE[i].key, qty);
            }
            snprintf(inv_json + ipos, sizeof(inv_json) - ipos, "}");

            // Challenges, Camp Upgrades & Trinkets (refreshed every ~1s = 5 ticks)
            static char challenges_json[4096] = "{}";
            static char camp_upgrades_json[1024] = "{\"available\":false}";
            static char trinkets_json[2048] = "{\"owned\":{},\"ingredients\":{}}";
            if (g_chal_refresh_ticks == 0 || ++g_chal_refresh_ticks >= 5) {
                BuildChallengesJson(challenges_json, sizeof(challenges_json));
                BuildCampUpgradesJson(camp_upgrades_json, sizeof(camp_upgrades_json));
                BuildTrinketsJson(inv_id, trinkets_json, sizeof(trinkets_json));
                g_chal_refresh_ticks = 1;
            }

            snprintf(local_buf, sizeof(local_buf),
                "{\n"
                "  \"bridge_active\": true,\n"
                "  \"in_game\": true,\n"
                "  \"player\": {\n"
                "    \"coords\": {\"x\": %.2f, \"y\": %.2f, \"z\": %.2f},\n"
                "    \"heading\": %.1f,\n"
                "    \"health\": %d,\n"
                "    \"max_health\": %d,\n"
                "    \"health_core\": %d,\n"
                "    \"stamina_core\": %d,\n"
                "    \"dead_eye_core\": %d,\n"
                "    \"health_rank\": %d,\n"
                "    \"stamina_rank\": %d,\n"
                "    \"dead_eye_rank\": %d,\n"
                "    \"cash_cents\": %d,\n"
                "    \"cash_dollars\": %.2f,\n"
                "    \"bounty_raw\": %d,\n"
                "    \"wanted_level\": %d,\n"
                "    \"active_weapon\": \"%s\",\n"
                "    \"active_weapon_hash\": \"0x%08X\",\n"
                "    \"inventory_id\": %d,\n"
                "    \"owned_weapons\": %s,\n"
                "    \"arrows\": %s,\n"
                "    \"inventory\": %s\n"
                "  },\n"
                "  \"horse\": {\n"
                "    \"active\": %s,\n"
                "    \"on_mount\": %s,\n"
                "    \"model_hash\": \"0x%08X\",\n"
                "    \"coords\": {\"x\": %.2f, \"y\": %.2f, \"z\": %.2f},\n"
                "    \"distance\": %.2f,\n"
                "    \"health\": %d,\n"
                "    \"max_health\": %d,\n"
                "    \"health_core\": %d,\n"
                "    \"stamina_core\": %d,\n"
                "    \"bonding_rank\": %d\n"
                "  },\n"
                "  \"world\": {\n"
                "    \"time\": \"%02d:%02d\",\n"
                "    \"temperature_c\": %.1f,\n"
                "    \"state_hash\": \"0x%08X\",\n"
                "    \"town_hash\": \"0x%08X\",\n"
                "    \"district_hash\": \"0x%08X\",\n"
                "    \"waypoint_active\": %s,\n"
                "    \"waypoint_coords\": {\"x\": %.2f, \"y\": %.2f}\n"
                "  },\n"
                "  \"challenges\": %s,\n"
                "  \"camp_upgrades\": %s,\n"
                "  \"trinkets\": %s\n"
                "}",
                px, py, pz,
                heading,
                health, max_health,
                health_core, stamina_core, dead_eye_core,
                health_rank, stamina_rank, dead_eye_rank,
                cash_cents, (double)cash_cents / 100.0,
                bounty_cents, wanted_level,
                cur_wep_buf, cur_weapon_hash,
                inv_id,
                weapons_json,
                arrows_json,
                inv_json,
                has_horse ? "true" : "false",
                on_mount ? "true" : "false",
                h_model,
                hx, hy, hz,
                h_dist,
                h_health, h_max_health,
                h_health_core, h_stamina_core,
                h_bonding,
                hours, minutes,
                temp_c,
                state_hash, town_hash, district_hash,
                wp_active ? "true" : "false",
                wpx, wpy,
                challenges_json,
                camp_upgrades_json,
                trinkets_json
            );
    }

    EnterCriticalSection(&g_cs);
    snprintf(g_json_buf, sizeof(g_json_buf), "%s", local_buf);
    LeaveCriticalSection(&g_cs);

    InterlockedExchange(&g_inTick, 0);
}

static void HookedScriptWait(DWORD dwMilliseconds) {
    if (!InterlockedCompareExchange(&g_scriptMainActive, 0, 0) && g_running) {
        ULONGLONG now = GetTickCount64();
        if (now - g_lastTickMs >= 200) {
            g_lastTickMs = now;
            TickTelemetryOnce();
        }
    }
    if (fn_realScriptWait) {
        fn_realScriptWait(dwMilliseconds);
    }
}

static void ScriptMain() {
    InterlockedExchange(&g_scriptMainActive, 1);
    while (g_running) {
        TickTelemetryOnce();
        if (fn_realScriptWait) fn_realScriptWait(200);
        else if (fn_scriptWait) fn_scriptWait(200);
    }
}

static bool ResolveScriptHook() {
    HMODULE hSH = GetModuleHandleA("ScriptHookRDR2.dll");
    if (!hSH) return false;

    fn_scriptRegister   = (fn_scriptRegister_t)  GetProcAddress(hSH, "?scriptRegister@@YAXPEAUHINSTANCE__@@P6AXXZ@Z");
    fn_scriptUnregister = (fn_scriptUnregister_t)GetProcAddress(hSH, "?scriptUnregister@@YAXPEAUHINSTANCE__@@@Z");
    fn_scriptWait       = (fn_scriptWait_t)      GetProcAddress(hSH, "?scriptWait@@YAXK@Z");
    fn_nativeInit       = (fn_nativeInit_t)      GetProcAddress(hSH, "?nativeInit@@YAX_K@Z");
    fn_nativePush64     = (fn_nativePush64_t)    GetProcAddress(hSH, "?nativePush64@@YAX_K@Z");
    fn_nativeCall       = (fn_nativeCall_t)      GetProcAddress(hSH, "?nativeCall@@YAPEA_KXZ");
    fn_getGlobalPtr     = (fn_getGlobalPtr_t)    GetProcAddress(hSH, "?getGlobalPtr@@YAPEA_KH@Z");

    return (fn_scriptRegister && fn_scriptUnregister && fn_scriptWait &&
            fn_nativeInit && fn_nativePush64 && fn_nativeCall);
}

static void HookScriptWait() {
    if (!fn_scriptWait || g_scriptWaitHooked) return;
    uint8_t* stub = (uint8_t*)fn_scriptWait;
    if (stub[0] != 0xE9) return;

    int32_t rel = 0;
    memcpy(&rel, stub + 1, sizeof(rel));
    fn_realScriptWait = (fn_scriptWait_t)(stub + 5 + rel);
    memcpy(g_origScriptWaitBytes, stub, 16);

    DWORD oldProt = 0;
    if (VirtualProtect(stub, 16, PAGE_EXECUTE_READWRITE, &oldProt)) {
        uint64_t hookAddr = (uint64_t)(uintptr_t)&HookedScriptWait;
        uint8_t patch[16];
        memset(patch, 0xCC, sizeof(patch));
        patch[0] = 0xFF;
        patch[1] = 0x25;
        patch[2] = 0x00;
        patch[3] = 0x00;
        patch[4] = 0x00;
        patch[5] = 0x00;
        memcpy(patch + 6, &hookAddr, sizeof(hookAddr));

        // Write high bytes first while rel32 jump at [0..4] is intact, then atomically swap [0..7]
        memcpy(stub + 8, patch + 8, 8);
        if (((uintptr_t)stub & 7) == 0) {
            LONGLONG first8 = 0;
            memcpy(&first8, patch, 8);
            InterlockedExchange64((volatile LONGLONG*)stub, first8);
        } else {
            memcpy(stub, patch, 8);
        }

        VirtualProtect(stub, 16, oldProt, &oldProt);
        FlushInstructionCache(GetCurrentProcess(), stub, 16);
        g_scriptWaitHooked = true;
    }
}

static void UnhookScriptWait() {
    if (!g_scriptWaitHooked || !fn_scriptWait) return;
    uint8_t* stub = (uint8_t*)fn_scriptWait;
    DWORD oldProt = 0;
    if (VirtualProtect(stub, 16, PAGE_EXECUTE_READWRITE, &oldProt)) {
        if (((uintptr_t)stub & 7) == 0) {
            LONGLONG origFirst8 = 0;
            memcpy(&origFirst8, g_origScriptWaitBytes, 8);
            InterlockedExchange64((volatile LONGLONG*)stub, origFirst8);
        } else {
            memcpy(stub, g_origScriptWaitBytes, 8);
        }
        memcpy(stub + 8, g_origScriptWaitBytes + 8, 8);
        VirtualProtect(stub, 16, oldProt, &oldProt);
        FlushInstructionCache(GetCurrentProcess(), stub, 16);
        g_scriptWaitHooked = false;
    }
}

static void InitBridge(HMODULE hMod) {
    if (ResolveScriptHook()) {
        fn_scriptRegister(hMod, ScriptMain);
        HookScriptWait();
    }
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID) {
    switch (ul_reason_for_call) {
    case DLL_PROCESS_ATTACH:
        DisableThreadLibraryCalls(hModule);
        g_hModule = hModule;
        if (!g_cs_initialized) {
            InitializeCriticalSection(&g_cs);
            g_cs_initialized = 1;
        }
        InitBridge(hModule);
        if (InterlockedCompareExchange(&g_server_started, 1, 0) == 0) {
            HANDLE hThread = CreateThread(nullptr, 0, HttpServerThread, nullptr, 0, nullptr);
            if (hThread) CloseHandle(hThread);
        }
        break;
    case DLL_PROCESS_DETACH:
        g_running = 0;
        UnhookScriptWait();
        if (g_listen_sock != INVALID_SOCKET) {
            closesocket(g_listen_sock);
            g_listen_sock = INVALID_SOCKET;
        }
        if (fn_scriptUnregister && g_hModule) {
            fn_scriptUnregister(g_hModule);
        }
        break;
    }
    return TRUE;
}

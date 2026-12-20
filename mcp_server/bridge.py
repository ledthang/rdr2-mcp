"""
RDR2 Live Telemetry Bridge
Connects to a running Red Dead Redemption 2 instance via:
1. ScriptHook HTTP Telemetry (when RDR2_MCP_Bridge.asi is active on localhost:28999)
2. Windows process and window metadata (no telemetry fallback in MCP status)
"""

import os
import math
import time
import ctypes
from typing import Dict, Any, Optional, Tuple
from pathlib import Path

from telemetry_http import fetch_status
from telemetry_state import TelemetryReader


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
        self._telemetry = TelemetryReader(lambda: fetch_status(self.port))
        self.last_known_pid = None
        self.last_known_hwnd = None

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

    def get_full_status(self) -> Dict[str, Any]:
        """Return process state and fresh, authenticated telemetry only."""
        proc = self.find_game_process()
        if not proc:
            health, _ = self._telemetry.disconnected()
            return {
                "running": False,
                "message": "Red Dead Redemption 2 is not currently running.",
                "bridge_mode": "offline",
                "telemetry_health": health,
            }
        hwnd = self.find_game_window()
        rect = self.get_window_rect(hwnd) if hwnd else None
        health, telemetry = self._telemetry.read()
        result = {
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

    def capture_screenshot(self, output_dir: Optional[str] = None) -> Dict[str, Any]:
        """Capture the running RDR2 game screen to a local PNG file."""
        hwnd = self.find_game_window()
        if not hwnd:
            return {"success": False, "error": "RDR2 game window not found."}

        rect = self.get_window_rect(hwnd)
        if not rect or rect[2] <= 0 or rect[3] <= 0:
            return {"success": False, "error": "Invalid window dimensions."}

        left, top, width, height = rect

        if not output_dir:
            output_dir = os.path.join(str(Path.home()), ".rdr2_mcp", "captures")
        os.makedirs(output_dir, exist_ok=True)

        filename = f"rdr2_capture_{int(time.time())}.png"
        filepath = os.path.join(output_dir, filename)

        # Ensure game window is restored and foreground
        try:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.keybd_event(0, 0, 0, 0)
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.4)
        except Exception:
            pass

        # Attempt capture via PIL/Pillow if installed
        try:
            from PIL import ImageGrab
            # Bounding box: left, top, right, bottom
            bbox = (left, top, left + width, top + height)
            img = ImageGrab.grab(bbox=bbox)
            img.save(filepath, "PNG")
            return {
                "success": True,
                "path": filepath,
                "filename": filename,
                "width": width,
                "height": height,
                "aspect_ratio": f"{width}:{height}"
            }
        except ImportError:
            pass

        # Fallback to PowerShell GDI capture
        ps_cmd = f"""
        Add-Type -AssemblyName System.Windows.Forms
        Add-Type -AssemblyName System.Drawing
        $bmp = New-Object System.Drawing.Bitmap {width}, {height}
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.CopyFromScreen({left}, {top}, 0, 0, (New-Object System.Drawing.Size({width}, {height})))
        $bmp.Save('{filepath}', [System.Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose()
        $bmp.Dispose()
        """
        import subprocess
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True)
        if os.path.exists(filepath):
            return {
                "success": True,
                "path": filepath,
                "filename": filename,
                "width": width,
                "height": height
            }

        return {"success": False, "error": f"Capture failed: {res.stderr.decode('utf-8', errors='ignore')}"}

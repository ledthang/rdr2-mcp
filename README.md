# RDR2-MCP: Model Context Protocol Server for Red Dead Redemption 2

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![MCP Protocol](https://img.shields.io/badge/MCP-2024--11--05-blue.svg)](https://modelcontextprotocol.io/)
[![Game](https://img.shields.io/badge/RDR2-v1.0.1491%2B-red.svg)](https://www.rockstargames.com/reddeadredemption2)
[![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey.svg)](https://www.microsoft.com/windows)

> [!CAUTION]
> **Story Mode Only — Do NOT use in Red Dead Online.**  
> Use this ScriptHookRDR2 plugin only in Story Mode. It does not support Red Dead Online.
>
> **No Third-Party Binaries Included:** Requires [ScriptHookRDR2](http://www.dev-c.com/rdr2/scripthookrdr2/) downloaded separately from its official source. No Rockstar Games assets, proprietary binaries, or third-party DLLs are distributed in this repository.

**RDR2-MCP** is an open-source [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) bridge that connects AI assistants and coding agents (such as **Google Antigravity**, **Claude Desktop**, **Claude Code**, **Cursor**, and **VS Code**) directly to a live running session of **Red Dead Redemption 2** (PC Story Mode).

---

## 🌟 Features

* **⚡ Real-Time Player Telemetry (`rdr2_player_state`):** Live query of Arthur's world coordinates (`x, y, z`), heading, region/town & nearest landmark, health/stamina/dead-eye cores & ranks, cash balance, bounty & wanted level, active & owned weapons (including ammo & arrow counts), and consumables/herbs inventory.
* **🏆 Live Challenge Tracking (`rdr2_challenges`):** Tracks all **9 Story Mode challenge categories (90 ranks total)** — Bandit, Explorer, Gambler, Herbalist, Horseman, Master Hunter, Sharpshooter, Survivalist, and Weapons Expert — with observed completed ranks and active rank objectives/targets. Numerical objective counters and goal completion are unavailable until a reliable read-only native is verified; see [challenge telemetry evidence](docs/challenge-telemetry.md).
* **🏕️ Live Camp Upgrades Tracking (`rdr2_camp_upgrades`):** Experimental tracking of **8 Camp Ledger upgrades** (Lodging / Fast Travel Map, Provisions, Medicine, Munitions, Leather Working Tools, Horse Station, Chicken Coop, Camp Boat) with current tier, unlock flags, next tier price, and remaining total cost.
* **📿 Live Trinkets & Talismans Tracker (`rdr2_trinkets`):** Tracks all **25 Story Mode Trinkets & Talismans**, active passive bonuses, missing items with sources, and **9 rare Talisman crafting ingredients** (Silver Chain Bracelet, Quartz Chunk, Abalone Shell Fragment, Cobalt Petrified Wood, etc.) currently in Arthur's satchel.
* **🐴 Horse Tracking (`rdr2_horse_state`):** Monitor your active horse's spawn & mounted status, model hash, distance to Arthur, health/stamina cores & values, and bonding rank.
* **🗺️ World & Environment (`rdr2_world_info`):** Read in-game clock time, ambient temperature (`°C`), active state/town/district names, and waypoint status.
* **📖 Offline RDR2 Encyclopedia (`rdr2_encyclopedia`):** Instant lookup database for legendary animal locations & trinkets/talismans, hunting weapon tiers, Pearson satchel recipes, and camp upgrades.
* **🔌 Hybrid Dual Bridge Architecture:**
  1. **Native In-Game Bridge (`RDR2_MCP_Bridge.asi`):** ScriptHookRDR2 plugin with an authenticated, read-only HTTP endpoint on loopback. MCP status no longer falls back to process memory when the bridge is unavailable or stale. The ASI publishes a synchronized snapshot, with no shared memory export or external write path. The native HTTP telemetry bridge never accepts route commands; the MCP server can optionally forward confirmed GPS requests through a separate local control socket.
  2. **Non-Invasive Process Bridge (Fallback):** Reports Windows process and window metadata only when the ASI is unavailable.

---

## 🏛️ Architecture

```
+-----------------------------------------------------------------------------------+
|                           Red Dead Redemption 2 (PC)                              |
|                                                                                   |
|  [ RDR2_MCP_Bridge.asi (ScriptHookRDR2) ]          [ RDR2.exe Process & Window ]  |
|   Synchronized Snapshot + HTTP (:28999)                  Process metadata        |
+-----------------------------------------------------------------------------------+
                             ▲                                    ▲
                             │ Authenticated loopback HTTP      │ Win32 API
                             ▼                                    ▼
+-----------------------------------------------------------------------------------+
|                             rdr2-mcp Python Server                                |
|                                                                                   |
|  - Read-only HTTP snapshots and process status                                    |
|  - Live Trackers (Challenges, Camp Upgrades, Trinkets & Talismans)                |
|  - Offline RDR2 Encyclopedia (Hunting, Satchels, Trinkets, Camp Upgrades)         |
|  - FastMCP local stdio transport                                        |
+-----------------------------------------------------------------------------------+
                                         ▲
                                         │ JSON-RPC (stdio)
                                         ▼
+-----------------------------------------------------------------------------------+
|                             AI Assistant / Agent                                  |
|         (Google Antigravity, Claude Desktop, Claude Code, Cursor, VS Code)        |
+-----------------------------------------------------------------------------------+
```

---

## 🛠️ Available MCP Tools

| Tool | Description |
|---|---|
| `rdr2_status` | Checks the connection status to `RDR2.exe`, active process info, window resolution, and bridge mode. |
| `rdr2_player_state` | Retrieves Arthur's live coordinates, heading, region, nearest landmark, cores/ranks, cash, bounty/wanted status, weapons, ammo, and inventory. |
| `rdr2_horse_state` | Retrieves the active horse's mounted state, distance, health, stamina, model hash, and bonding rank. |
| `rdr2_world_info` | Retrieves the in-game clock time, temperature (`°C`), state/town/district, and waypoint state. |
| `rdr2_challenges` | Retrieves live Story Mode challenge progress across all 9 categories (`bandit`, `explorer`, `gambler`, `herbalist`, `horseman`, `master_hunter`, `sharpshooter`, `survivalist`, `weapons_expert`). |
| `rdr2_camp_upgrades` | Retrieves live Camp Ledger upgrade status (Lodging / Fast Travel Map, Provisions, Medicine, Munitions, Leather Working Tools, Horse Station, Chicken Coop, Boat) and remaining cost. |
| `rdr2_trinkets` | Retrieves live status of all 25 Trinkets & Talismans (`all`, `owned`, `missing`, `talismans`, `trinkets`), active passive bonuses, and rare Talisman ingredients in Arthur's satchel. |
| `rdr2_encyclopedia` | Queries the offline database for `satchels`, `animals` (legendary), `camp` (upgrades), or `hunting` (weapon tiers). |

---

## 🤖 Install with an AI Agent (Copy-Paste Prompt)

Using **Google Antigravity**, **Claude Code**, **Cursor**, or another agentic IDE? Paste this prompt and let your AI set everything up automatically:

```text
Install and configure rdr2-mcp from https://github.com/ledthang/rdr2-mcp on my Windows PC for Red Dead Redemption 2 (Story Mode only):

1. Clone https://github.com/ledthang/rdr2-mcp.git into a clean local folder and install Python dependencies (`py -3.12 -m pip install --only-binary=:all: --require-hashes -r mcp_server/requirements.txt`).
2. Locate my Red Dead Redemption 2 installation directory and verify whether `ScriptHookRDR2.dll` and an ASI loader (`dinput8.dll`) are present (if missing, tell me where to download ScriptHookRDR2 from dev-c.com).
3. Build `mod_asi/src/main.cpp` into `RDR2_MCP_Bridge.asi` using either CMake + MSVC or a portable Zig C++ compiler (`zig c++ -target x86_64-windows-gnu -shared -O2 -DWIN32_LEAN_AND_MEAN -D_CRT_SECURE_NO_WARNINGS -o mod_asi/build/RDR2_MCP_Bridge.asi mod_asi/src/main.cpp -lws2_32 -luser32 -lbcrypt`), and copy `RDR2_MCP_Bridge.asi` into my RDR2 game root directory.
4. Add the `rdr2` MCP server entry pointing to my local `mcp_server/server.py` in my MCP client configuration file.
5. Verify all Python modules compile cleanly (`py -m py_compile mcp_server/*.py`) and test `rdr2_status` once the MCP server is reloaded.
```

---

## 🚀 Manual Quick Start

See the [operator runbook](docs/RUNBOOK.md) for packaged installation, secrets, MCPHub, acceptance checks, and rollback.

### 1. Requirements
* Windows 10 / 11 (64-bit)
* Python x64 (use a version compatible with the locked wheels; Python 3.14 was used in live deployment)
* Red Dead Redemption 2 PC (Story Mode)
* Optional (for full native telemetry and trackers):
  * [ScriptHookRDR2](http://www.dev-c.com/rdr2/scripthookrdr2/) (`ScriptHookRDR2.dll` + ASI loader such as `dinput8.dll`)
  * Either **CMake + MSVC (Visual Studio Build Tools)** *or* portable **[Zig 0.13+](https://ziglang.org/download/)** (~50 MB, no Visual Studio install required) to compile `RDR2_MCP_Bridge.asi`

### 2. Installation
Clone the repository and install Python dependencies:
```bash
git clone https://github.com/ledthang/rdr2-mcp.git
cd rdr2-mcp
py -3.12 -m pip install --only-binary=:all: --require-hashes -r mcp_server/requirements.txt
```

### MCP transports

The default entry point is FastMCP over stdio for local use. The authenticated HTTP
server defaults to the offline encyclopedia. On Windows, opt in to authenticated
read-only Story Mode telemetry using `--live-http`. GPS is disabled over HTTP by default; explicitly enable it with `--http-waypoints` alongside `--live-http`. Optional native debugging is separately gated by `RDR2_ENABLE_DIAGNOSTICS=1` in the game process and `--http-diagnostics` on the authenticated live MCP server. See the [diagnostic runbook](docs/RUNBOOK.md#opt-in-native-diagnostics).
Start it locally with `py -3.12 mcp_server/server.py --transport streamable-http`.
The endpoint is `http://127.0.0.1:8765/mcp`. Set `RDR2_MCP_HTTP_TOKEN` to a fresh
random 32-byte secret encoded as 64 lowercase hex characters and configure the client
to send it as a bearer header. Use a different secret from `RDR2_BRIDGE_TOKEN`.
Keep loopback as the default. Explicit private LAN binding is available via `--host` and `--allowed-host`; prefer encrypted forwarding and follow the firewall and authentication guidance in the [MCPHub runbook](docs/RUNBOOK.md#live-http-and-optional-screenshots).

### Local telemetry authentication

Set the same `RDR2_BRIDGE_TOKEN` in the game and MCP server process environments.
Use a fresh random 32-byte secret encoded as 64 lowercase hex characters. Restart the
launcher, game and MCP client after updating the environment. Avoid putting the token
in checked-in client configuration or pasting it into chat. Without a valid token the
native HTTP listener does not start. Keep this endpoint on loopback; do not proxy it to
a LAN or the internet.

Use the matching ASI and Python server together. The native status payload includes
schema version, producer instance, sample sequence and capture time. `rdr2_status`
reports `telemetry_health.state` as `starting`, `connected`, `stale`, `disconnected`,
`unverified_mode`,
`invalid` or `incompatible`. Stale or disconnected data is never returned as live.
Polling is demand-driven and limited to one request every 250 ms per MCP server.
A fresh sample after a disconnect or producer restart is marked as reconnected.
The supported ScriptHook callback publishes no game data unless the active-player
and inactive-network checks all succeed. Missing or ambiguous results deny telemetry.
The legacy input and direct-write waypoint tools are not exposed. The opt-in Story Mode GPS route below is a separate local queue. Red Dead Online is not supported.

### Optional screenshots (Windows)

Set `RDR2_ENABLE_SCREENSHOTS=1` in the local MCP server environment and restart
the client to expose `rdr2_screenshot`. Only call with `confirm=true` once the
player agrees to send the image to the MCP client. The game must be visible, in
the foreground, and providing authenticated Story Mode telemetry. The tool
returns one bounded PNG as MCP image content; it never saves an image or falls
back to reading the desktop. A minimized game, a timed-out capture, or a blank
DirectX capture returns an unavailable result. Screenshots are not available
through the offline HTTP endpoint. For live HTTP, additionally pass `--http-screenshots`.
The confirmation argument is a client convention, not proof of human approval.

### Companion tools and reliability limits

- `rdr2_inventory_changes`: demand-driven net count changes within the tracked catalog
  (not a full satchel, pickup event log, or proof of item acquisition). Resets on
  connection/producer changes, invalid counts or sampling gaps above two seconds.
- `rdr2_mission_state`: advisory native mission flag; title, objective and chapter are
  not inferred. Use optional screenshots for visual context when the player agrees.
- Reference tools accept caller-declared `chapter` and explicit `allow_spoilers`.
  Acquisition hints for trinkets are hidden by default; animal/camp lookup requires
  chapter 2+ or opt-in. This is not an automatic save-aware spoiler filter.
- Camp ledger globals are build-dependent and disabled by default. Only for
  experimental validation, set `RDR2_ENABLE_EXPERIMENTAL_CAMP=1` in the game
  environment. Reads are limited to the exact RDR2.exe file version 1.0.1491.50.
  Unknown or invalid data does not produce a remaining-cost estimate. The
  separate ledger donation scalar is reported in raw units only; Pearson ownership
  and crafting progress remain unavailable. See [source evidence](https://github.com/ledthang/rdr2-mcp/blob/main/docs/CAMP-LEDGER.md).

### Experimental Story Mode GPS route (local stdio or opt-in live HTTP)

Off by default. Use only in Story Mode. Set `RDR2_ENABLE_WAYPOINTS=1` and a fresh
`RDR2_WAYPOINT_TOKEN` (64 lowercase hex characters) in both the game and local
MCP server process environments, in addition to `RDR2_BRIDGE_TOKEN`. Keep
all tokens distinct and out of checked-in configuration. Restart both processes.
This enables a separate loopback-only control socket (TCP 29000); do not expose
it directly to the network. The MCP server verifies the connected
socket is owned by the RDR2 process before sending the token.

Call `rdr2_waypoint_session` for the instance epoch and last request ID, then
use an ID greater than `last_id` for one confirmed `rdr2_waypoint_submit` request.
The RDR2 game thread rechecks mode, pause/loading state, and active player at
dispatch. Pending requests expire after two seconds. Poll
`rdr2_waypoint_status` with the same epoch and ID. Lost responses are
**unconfirmed**, not safe to replay; do not auto-resubmit. A new game instance
never accepts an old epoch. Only the latest accepted ID retains its receipt.

This draws a custom GPS multi-route to x/y/z and can replace another custom
multi-route. It is not the standard red waypoint pin and does not clear the
player's pin. `dispatched` confirms the native calls were issued, not that the
route appeared. Open the map to verify the effect. The pilot does not refresh
or replay a route automatically. Disable the flag and restart to turn off
commands.

### 3. Building `RDR2_MCP_Bridge.asi` from Source (Recommended)
`mod_asi` requires **zero external ScriptHook SDK headers** — `RDR2_MCP_Bridge.asi` resolves the required `ScriptHookRDR2.dll` exports at runtime. The listener starts only when ScriptHook invokes the registered script callback. If the required exports are missing, no native telemetry listener starts; there is no executable-patching fallback.

**Option A — Portable Zig C++ (fastest, single command, no Visual Studio needed):**
```powershell
mkdir mod_asi\build -Force
zig c++ -target x86_64-windows-gnu -shared -O2 -DWIN32_LEAN_AND_MEAN -D_CRT_SECURE_NO_WARNINGS `
  -o mod_asi\build\RDR2_MCP_Bridge.asi mod_asi\src\main.cpp -lws2_32 -luser32 -lbcrypt
```

**Option B — CMake + Visual Studio (MSVC):**
```powershell
cmake -S mod_asi -B mod_asi/build -A x64
cmake --build mod_asi/build --config Release
```

Copy the resulting `RDR2_MCP_Bridge.asi` into your Red Dead Redemption 2 root directory alongside `ScriptHookRDR2.dll` and your ASI loader (`dinput8.dll`).

### 4. Adding to Antigravity / Claude Desktop / MCP Clients

Add the following to your MCP client configuration (see [client_config/](client_config/) for templates, e.g. `~/.gemini/config/mcp_config.json` or `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "rdr2": {
      "command": "py",
      "args": [
        "C:\\path\\to\\rdr2-mcp\\mcp_server\\server.py"
      ],
      "env": {
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```

---

## 💬 Example Prompts

Once connected while playing RDR2 Story Mode, you can ask your AI co-pilot things like:

* *"Check my Master Hunter challenge progress and guide me to the closest bear spawn."*
* *"Which Camp Ledger upgrades am I still missing and how much will they cost?"*
* *"Check my Trinkets & Talismans — do I already have the rare jewelry needed to craft any Talismans at the Fence?"*

---

## 🔧 Troubleshooting

* **`bridge_mode` shows `process_win32` instead of `native_scripthook`:** Make sure `RDR2_MCP_Bridge.asi`, `ScriptHookRDR2.dll`, and your ASI loader (`dinput8.dll`) are in the RDR2 root directory, then restart RDR2.
* **Updated `RDR2_MCP_Bridge.asi` doesn't show new fields yet:** Windows keeps the old `.asi` loaded in memory until `RDR2.exe` is restarted. Restart RDR2 (and reload your MCP client if new tools were added to `server.py`).

---

## 📜 License & Disclaimer
This project is licensed under the [MIT License](LICENSE).  
*Red Dead Redemption 2* is a trademark of Rockstar Games / Take-Two Interactive. This project is an independent, non-commercial community tool intended solely for single-player Story Mode experimentation and accessibility, and is not affiliated with or endorsed by Rockstar Games.

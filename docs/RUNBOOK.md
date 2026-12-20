# Install, verify and roll back RDR2 MCP

Use the ASI only in the Windows PC **Story Mode**. Do not launch Red Dead Online
with it installed. The offline encyclopedia needs no game or ASI.

## Install a matching Windows build

1. Exit RDR2 fully. Keep a backup of the current plugin and Python configuration
   if upgrading. Pick a successful [Windows CI run](https://github.com/ledthang/rdr2-mcp/actions/workflows/windows-ci.yml)
   on the desired commit and download its `rdr2-mcp-windows-x64` artifact.
   Extract the downloaded **outer** archive into a separate staging directory.
   In that directory, run `Get-FileHash .\rdr2-mcp-windows-x64.zip -Algorithm SHA256`
   on the **inner** package ZIP and compare it with its sibling `SHA256SUMS.txt`.
   Only then extract the inner package. The checksum checks consistency with
   that run; it is not a separate publisher signature.
   For a source build, use the README's CMake build from the same commit.
2. In the extracted package or checkout, use a Python x64 version compatible with the locked wheels (Python 3.14 was used in live deployment):

   ```powershell
   py -3.14 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r mcp_server/requirements.txt
   ```

3. For live status, install the separately downloaded official ScriptHookRDR2
   and ASI loader per its instructions. Copy only the matching
   `RDR2_MCP_Bridge.asi` from this build to the game root. Don't replace the
   ScriptHook/loader while changing this plugin.
4. Create a local bridge secret. Keep it out of chat, source control, logs and
   command-line arguments. This PowerShell example stores it in your Windows
   user environment; omit the persistent save and set it via your own
   process launcher or secret manager if preferred.

   ```powershell
   $token = py -3.14 -c "import secrets; print(secrets.token_hex(32))"
   if ($token -cnotmatch '^[0-9a-f]{64}$') { throw 'Failed to generate bridge token' }
   [Environment]::SetEnvironmentVariable('RDR2_BRIDGE_TOKEN', $token, 'User')
   $env:RDR2_BRIDGE_TOKEN = $token
   Remove-Variable token
   ```

   Fully restart the game launcher and MCP client from an environment containing
   the same token, and verify they inherited it without printing its value.
   Existing parents can retain older environments; if necessary sign out and
   back in after setting the Windows user variable.
5. Set the MCP client command to the absolute path of
   `.venv\Scripts\python.exe` and its sole argument to the absolute path of
   `mcp_server\server.py`. This is **stdio**, not a URL. Configure the client to
   inherit the token or inject it through its private environment settings.

## Verify local behavior

- In a fresh process at the main menu, `rdr2_status` must not return live
  Arthur data. Load a Story Mode save and call again: expect
  `native_scripthook`, `telemetry_health.state: connected`, and a fresh sample.
  Close the game and verify the tool stops returning live data.
- `rdr2_player_state`, `rdr2_horse_state`, `rdr2_world_info`,
  `rdr2_challenges`, `rdr2_camp_upgrades` and `rdr2_trinkets` depend on native
  telemetry. Inventory, native hashes, units and progress labels are not a
  promise of complete or verified game coverage; compare with the game's own
  UI before relying on a value. Main menu, loading transitions, absent
  telemetry and stale samples are not live game state.
- `rdr2_encyclopedia` is offline reference data, not save-aware; it may contain
  later-game information. It works with the game closed.
- Stdio's optional GPS tools require the separate opt-in and token documented
  in the README. They never appear in the offline HTTP tool list. A
  `dispatched` receipt is not a verified on-map route.
- There is no arbitrary input or external process-memory fallback. Status
  without an authenticated native bridge shows process/window metadata only.

## Optional local MCPHub 1.4 pilot

The previously smoke-tested MCPHub 1.4.0 integration is **offline only**, on the same
host and network namespace as the FastMCP process. Live HTTP is an additional opt-in;
live telemetry and screenshots were verified through MCPHub 1.3.13 on 2026-12-20. Hub OAuth Inspector validation remains unresolved; this is not a claim of hub authorization acceptance. Keep both listeners
private. If MCPHub is in a container on a different network namespace, its
loopback does not reach the host. Do not expose the native bridge. Prefer the private tunnel described below. Use a same-namespace test instead.

Start the Python HTTP server with a fresh, distinct token (never the native
bridge or GPS token):

```powershell
$env:RDR2_MCP_HTTP_TOKEN = py -3.14 -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python.exe mcp_server\server.py --transport streamable-http --port 8765
```

In MCPHub, add a Streamable HTTP upstream named `rdr2offline` with URL
`http://127.0.0.1:8765/mcp`. Add the upstream HTTP header
`Authorization: Bearer <RDR2_MCP_HTTP_TOKEN>` using the generated token
through private settings. Do not publish the settings file with the header.
Enable and require MCPHub's own inbound authentication; give the caller a
**different** hub credential restricted to `rdr2offline`. Use the hub's
per-server endpoint, `/mcp/rdr2offline`, on its actual private listening
address. An upstream token does not protect the hub endpoint.

Acceptance with an MCP client: upstream without a bearer returns `401`;
an authorized hub caller can initialize, list **only** `rdr2_encyclopedia`,
and call it with `{"category":"satchels"}`. Check that a caller without the
hub credential is refused and that no telemetry, capture, input or GPS tools
are listed. This is not approval for a LAN, internet or production deployment.

## Live HTTP and optional screenshots

On the Windows gaming PC, with the matching ASI and bridge token configured,
start the same command above with `--live-http`. Keep the three bridge, HTTP and
(optional) GPS credentials distinct. For screenshots, set
`$env:RDR2_ENABLE_SCREENSHOTS = "1"` and add `--http-screenshots`.
The server and ASI default to loopback; GPS is disabled over HTTP by default. Explicitly add `--http-waypoints` to `--live-http` with `RDR2_ENABLE_WAYPOINTS=1` and a separate valid `RDR2_WAYPOINT_TOKEN` configured for both the game and Python process. Confirm each route submission; poll status rather than replaying an ambiguous request. The native GPS socket remains loopback-only.

For a trusted private LAN only, the Python endpoint can explicitly bind using
`--host 10.6.10.106 --allowed-host 10.6.10.106` (replace with your gaming PC IP).
Alternatively `--host 0.0.0.0` requires an explicit private IPv4 Host allowlist.
Restrict Windows Firewall inbound TCP 8765 to the hub source address. HTTP bearer
credentials are not encrypted; prefer the authenticated encrypted tunnel below.
Never expose the native ASI or GPS sockets.

For a remote private MCPHub, use a separately authenticated private tunnel
that terminates in the hub's network namespace (e.g. SSH remote forwarding
to loopback). Preserve the upstream Host as `127.0.0.1:8765`; the server
rejects unexpected hosts. Never publish the native bridge, GPS control port,
or Python endpoint directly to the internet. Configure distinct hub inbound
credentials and limit access to the intended upstream. Container namespaces
require explicit tunnel placement; no firewall opening is required.

## Real-game acceptance checklist (not covered by CI)

- Start/exit the game twice; verify listener cleanup (both loopback ports
  28999 and, when enabled, 29000) and a new producer ID. In an offline test
  environment with RDR2 stopped, reserve 28999 before starting Story Mode;
  expect no bridge listener or GPS; release it and restart the game. Reserve
  29000 instead and verify telemetry still works. Repeat restart with neither
  port reserved. CI covers these paths with a fake SDK, not real ScriptHook.
  Verify menu/loading states deny live data; do not launch Online.
- Compare health/core/rank, horse, weapon ammo, money, and challenge values
  with the UI. Record game build, save/chapter, expected value and actual value.
  Native reference: https://github.com/alloc8or/rdr3-nativedb-data .
- Compare tracked item counts before/after buying, consuming and looting;
  verify missing inventory ID is unavailable and a reconnect resets the baseline.
- Check mission flag before/during/after a mission. No title/objective is claimed.
- For experimental camp offsets, compare every ledger tier before and after
  purchasing an upgrade; keep disabled unless validated on the current build.
- Enable GPS locally and verify the route on the map; check expiry and old epoch
  rejection. Enable screenshots separately and confirm the visible game renders;
  test minimized/background and unavailable capture without exposing the desktop.
- Verify live MCPHub initialization, default read-only tool list, bearer rejection,
  screenshot and GPS opt-in, and absence of arbitrary input. No real-game result is assumed.

## Roll back

1. Stop the MCP client, HTTP pilot and game. Confirm `RDR2.exe` has exited
   before replacing or removing the ASI. Once activated, the bridge remains
   loaded until the game exits; hot reload is unsupported. A cooperative stop
   can close its listeners inside the process, but does not unload the ASI.
   The in-process integration stop export is one-way: ScriptMain requests both
   workers to stop and polls their thread handles with a 1.5 s drain budget,
   yielding to ScriptHook between checks. No thread is forcibly terminated; if
   Windows delays cleanup past the budget, the pinned ASI and its state remain
   valid until process exit. Missing/invalid telemetry token or occupied
   telemetry port fail startup closed. Optional GPS token/port failures leave
   telemetry available. Always restart the game to recover or replace the ASI.
2. Remove `RDR2_MCP_Bridge.asi` or restore the known-good ASI with its matching
   Python server. Leave unrelated mods and the loader alone.
3. Remove the MCP client entry and MCPHub upstream if no longer used. Revoke
   the dedicated hub credential and clear any related environment variables,
   then restart affected parent processes. Rotate a token if it was exposed.
4. Verify that the removed tools are no longer exposed; if rolling back to an
   earlier build, repeat the Story Mode-only checks with matching files.

## Optional local snapshot history

Runtime history is **off by default**. Set both environment variables before
starting the Python bridge, with an existing private local directory (outside
the repository and not shared/synced). For example, in PowerShell:

\`\`\`powershell
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\\RDR2-MCP" | Out-Null
$env:RDR2_RECORD_SNAPSHOTS = "1"
$env:RDR2_SNAPSHOT_DB = "$env:LOCALAPPDATA\\RDR2-MCP\\history.sqlite3"
\`\`\`

The bridge records distinct fresh, authenticated, PID-matched Story Mode
snapshots on tool calls, not on a separate polling loop. The latest 2,000
records or seven days (whichever is less) are retained; expired rows are removed
on writes or explicit prune. Failed/unverified/stale telemetry is not recorded.
The store is optional, best-effort, and never supplies live tools. No network
services or new MCP tools are used for history. Runtime records are versioned
SQLite; the satchel reference is versioned packaged JSON (other static catalogs
remain in Python pending migration). FTS5 and RTree are optional; the feature
probe reports availability, and snapshot storage uses ordinary SQLite indexes
regardless. Future static searches can fall back to ordinary iteration.

Run local offline commands from the repository/package root (no game needed):

\`\`\`powershell
python mcp_server/snapshot_cli.py features
python mcp_server/snapshot_cli.py --db "$env:RDR2_SNAPSHOT_DB" export --format jsonl
python mcp_server/snapshot_cli.py --db "$env:RDR2_SNAPSHOT_DB" replay 1
python mcp_server/snapshot_cli.py --db "$env:RDR2_SNAPSHOT_DB" diff 1 2
python mcp_server/snapshot_cli.py --db "$env:RDR2_SNAPSHOT_DB" import-fixture diagnostic.json
python mcp_server/snapshot_cli.py --db "$env:RDR2_SNAPSHOT_DB" prune
\`\`\`

\`import-fixture\` imports a locally saved diagnostic JSON object such as a #49
response, deduplicates sanitized content, and labels it diagnostic/historical.
It does not authenticate the fixture or feed it back to live telemetry. Export
supports JSON arrays and JSONL; record IDs identify entries for replay and
structural diff. All replay/export records are explicitly historical. Secret-like
keys, configured bridge tokens, Bearer values and token-shaped 64-hex strings
are redacted before storing, but game data may still be personal: inspect exports
before sharing. Retention removes rows, not necessarily every physical copy of
previous files/backups. Use a user-restricted directory (Windows inherited ACL),
and delete the DB only after stopping the bridge to discard history. Removing
\`RDR2_RECORD_SNAPSHOTS\` disables future recording but does not delete existing
history; prune manually when no new writes occur.


## Opt-in native diagnostics

Temporary developer capture for issues #35–#49; disabled by default. It does not
alter the game, enumerate memory, invoke caller-selected natives, persist data,
or add fields to normal `rdr2_status`.

1. With RDR2 fully stopped, configure `RDR2_ENABLE_DIAGNOSTICS=1` in the **game
   process environment** before launch, alongside the existing
   `RDR2_BRIDGE_TOKEN`. The ASI reads the flag once when ScriptMain starts.
2. Restart Python with the existing `--transport streamable-http --live-http`
   and authentication/Host configuration, plus `--http-diagnostics`.
   This extra flag is not supported on offline HTTP or stdio.
3. In Story Mode, call `rdr2_diagnostics(confirm=true)`. A separate
   authenticated local GET `/diagnostics` on port 28999 returns the same
   version-2 envelope, but with an independent sequence stream and a shared
   producer ID. Do not treat diagnostic sequence numbers as status sequences.
4. Capture Horseman I / Master Hunter II and the Indian Tobacco satchel count
   from the game UI, plus the diagnostic snapshot, then repeat after changing
   one value at a time. Keep capture timestamps, game build, and producer ID
   with the fixture. Never copy headers, tokens, or environment dumps.
5. Remove the flag and remove `--http-diagnostics`, then restart game and
   server when finished.

The game version is read from executable file-version metadata (null when
unavailable). Each fixed probe reports its native hash, typed inputs, low
32-bit raw return slot, typed result, validity and elapsed milliseconds.
A genuine returned zero differs from a null result; invalid booleans are not
coerced to true, negative integer returns remain visible as raw unsigned bits,
and unavailable/skipped calls are null. Inventory count is attempted only if
the local player's inventory ID is the documented Story Mode inventory (1).
Validity is a representation/argument check, **not** proof of correct gameplay
semantics, native availability or challenge scope. In particular, the
achievement progress/complete natives may not reflect Story Mode challenge UI.
The challenge goal identifiers are the existing project's candidate hashes.

At most twelve read-only probe calls start per sample, no more than once per
second. After a soft 10 ms budget, remaining calls are skipped; a single native
call already in progress cannot be preempted. The diagnostic payload is limited
to 8 KiB and excludes free-form strings, paths, secrets, pointers and arbitrary
requests. Native work stays on ScriptMain with existing Story Mode checks before
and after sampling. Unverified mode clears the sample; stale, mismatched PID,
unknown schema and malformed snapshots are rejected by the MCP reader.

Signature and item ID references (data references only, no copied third-party
implementation):
- [RDR2Mods STATS native list](https://www.rdr2mods.com/nativedb/index/_namespace64/):
  ranks completed/max (Hash → int), goal active (Hash, Hash → BOOL).
- [RRDR STATS native signatures](https://noloxoyt.github.io/RRDR2/stats.html):
  achievement progress (Hash, Hash → int), achievement complete
  (Hash, Hash → BOOL); not a verified Story Mode count API.
- [Inventory ID from ped](https://www.rdr2mods.com/nativedb/index/_namespace32/_0x13d234a2a3f66e63/)
  and [Story Mode inventory enum](https://noloxoyt.github.io/RRDR2/n/inventory/_INVENTORY_GET_INVENTORY_ID_FROM_PED.html):
  Ped → int.
- [Inventory count](https://www.rdr2mods.com/nativedb/index/_namespace32/_count_inventory_items-r1889/)
  and [typed signature](https://noloxoyt.github.io/RRDR2/n/inventory/_INVENTORY_GET_INVENTORY_ITEM_COUNT_WITH_ITEMID.html):
  int, Hash, BOOL → int; use false for p2.
- [Indian Tobacco item hash](https://github.com/femga/rdr3_discoveries/blob/master/useful_info_from_rpfs/textures/inventory_items/README.md):
  CONSUMABLE_HERB_INDIAN_TOBACCO (signed hash -597058368).

Actual game/UI alignment remains a live validation debt; passing offline
tests does not prove the raw values track UI changes.

## Read-only package diagnostics and capture metrics

From a matching Windows package or source tree:

```powershell
.\.venv\Scripts\python.exe mcp_server\deployment_cli.py verify-package .\rdr2-mcp-windows-x64.zip .\SHA256SUMS.txt
```

Use the **inner** ZIP from the extracted CI wrapper and the checksum from
that same trusted CI run, not a checksum supplied independently by the ZIP.
The verifier checks the supplied SHA-256 manifest and expected package members
without extracting or executing them. Optional `--installed-asi` and
`--installed-server` take the explicit ASI and `server.py` files and compare
those bytes only; a mismatch exits nonzero. This neither proves publisher
authenticity nor identifies what is currently loaded in the game process.
It never installs, backs up, modifies, or restores anything. For a manual
rollback, use the same known-good package for both components; see Roll back.

To summarize previously recorded capture timing, pass a JSONL file from
`snapshot_cli.py --db <private-db> export --kind telemetry --format jsonl` to
`deployment_cli.py capture-metrics <private-jsonl>`. Only explicitly historical
rows are considered. Results report median/max age at recording and observed
capture intervals within each producer, excluding nonmonotonic samples and
flagging clock reversals. On-demand samples are not a continuous performance
trace, and these values cannot establish game FPS, HTTP RTT, or dropped frames.
The command adds no sampling, writes no records, and prints no sample payloads.

When both replay records contain the bounded horse attachment payload,
`session_summary.py` compares only documented slots. Missing observations
never mean an empty slot or item loss; the two samples could even show
different active horses. `--warnings` can flag that a previously observed
slot is not observed in the newer record; it does not infer loss or quantity.

For an explicit reusable checkpoint, select an existing telemetry record ID
and export its labeled summary-only copy to a file you choose:

```powershell
.\.venv\Scripts\python.exe mcp_server\snapshot_cli.py --db <private-db> checkpoint 12 --label "Start of run" > start.json
```

The checkpoint deliberately omits coordinates, inventory and unrelated raw
sample data. Compare the file with a later replay record or another checkpoint
using `session_summary.py`. The CLI reads existing history only and writes
JSON to stdout; it neither marks a live sample nor changes the database.

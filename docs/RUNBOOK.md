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
2. In the extracted package or checkout, use Python 3.12 x64:

   ```powershell
   py -3.12 -m venv .venv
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
   $token = py -3.12 -c "import secrets; print(secrets.token_hex(32))"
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

The smoke-tested MCPHub 1.4.0 integration is **offline only**, on the same
host and network namespace as the FastMCP process. Keep both listeners
private. If MCPHub is in a container on a different network namespace, its
loopback does not reach the host. Do not solve that by binding the native
bridge or this pilot to all interfaces. Use a same-namespace test instead.

Start the Python HTTP server with a fresh, distinct token (never the native
bridge or GPS token):

```powershell
$env:RDR2_MCP_HTTP_TOKEN = py -3.12 -c "import secrets; print(secrets.token_hex(32))"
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

## Roll back

1. Stop the MCP client, HTTP pilot and game. Confirm `RDR2.exe` has exited
   before replacing or removing the ASI. Once activated, the bridge remains
   loaded until the game exits; hot reload is unsupported. A cooperative stop
   can close its listeners inside the process, but does not unload the ASI.
2. Remove `RDR2_MCP_Bridge.asi` or restore the known-good ASI with its matching
   Python server. Leave unrelated mods and the loader alone.
3. Remove the MCP client entry and MCPHub upstream if no longer used. Revoke
   the dedicated hub credential and clear any related environment variables,
   then restart affected parent processes. Rotate a token if it was exposed.
4. Verify that the removed tools are no longer exposed; if rolling back to an
   earlier build, repeat the Story Mode-only checks with matching files.

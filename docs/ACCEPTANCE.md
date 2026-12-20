# Pre-deployment audit and acceptance

This is a test plan, not evidence of successful in-game validation.

## DLL lifecycle (#2)

Source inspection: ScriptMain pins the module before creating the HTTP worker.
The process-lifetime policy prevents explicit unload after activation. DllMain
does not start or join workers; it does register the SDK callback on attach and
unregister on explicit detach before activation. Rdr2McpRequestStop sets the
atomic running flag; HTTP and GPS workers poll it and close their sockets.
There is no public remote shutdown operation or synchronous join guarantee.

Windows acceptance on a disposable Story Mode session:
- Missing or malformed bridge token: no HTTP listener.
- Occupied bridge port: no second listener; no crash or repeated worker startup.
- Occupied GPS port: telemetry remains usable; GPS reports unavailable.
- Normal game exit: both listeners disappear and game exits normally.
- In-process stop integration test (test harness only): verify both listeners
  close within the documented socket deadlines plus scheduling allowance.
- Never attempt live DLL unload or inject a stop call into the running game.

## MCPHub (#11)

Use the documented explicit private bind, distinct credentials and source-IP
firewall restriction. Check missing/wrong bearer returns 401; correct bearer
with unlisted Host is rejected; correct bearer and Host initialize successfully.
Verify the hub's own authorization rejects unauthorized clients. Native ports
28999 and 29000 must not listen on LAN interfaces.

## GPS (#7)

Confirm disabled-by-default registry, explicit opt-in, session epoch, positive
request ID, confirmation requirement, duplicate/conflict handling, and polling
after ambiguous responses. In Story Mode verify the custom route visually.
Dispatched is not proof of a visible route. Do not replay uncertain requests.

## Telemetry (#14)

Compare a single fresh snapshot against game UI while stationary, then repeat
after one controlled change per field. Record build, producer, sequence and
observed UI value. Do not assume raw native values equal UI units.

| Field | Acceptance |
| --- | --- |
| Cash | Compare dollars and cents with satchel UI |
| Health and cores | Compare raw values and visible core/rank; avoid assuming UI bar scale |
| Horse | Compare mounted state, model, bonding and cores; distinguish last mount from current mount |
| Ammo | Compare weapon-specific counts and shared ammo pools |
| Inventory | Compare tracked catalog entries only, including one acquisition and consumption |
| Bounty | Preserve raw value until unit and region semantics verified |
| Challenges | Compare each category with progress menu |
| Camp | Disabled by default; do not enable unverified globals for acceptance |
| Trinkets | Compare owned items and tracked ingredients; absence is not proof of full inventory |
| World | Compare clock, region and waypoint; temperature unit requires verification |

## Mission detection (#15)

Current implementation samples MISC::GET_MISSION_FLAG (0xB15CD1CF58771DE1)
as an advisory tri-state. It does not identify mission title, chapter or objective.
A false flag is not proof that no activity is in progress. A title/objective
implementation requires verified supported native signatures or an explicitly
confirmed game-window screenshot interpreted by the client. Do not scan process
memory, infer mission identity from coordinates alone, or expose guessed chapter
progress. Screenshot interpretation is a possible fallback, not a verified
structured mission API. Keep mission detection advisory pending further research.

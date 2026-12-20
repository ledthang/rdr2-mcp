# Opt-in local MCP history comparison

The offline [session summary](SESSION_SUMMARY.md) remains available without
exposing history to an MCP client. To allow comparison over **local stdio**,
set `RDR2_ENABLE_MCP_HISTORY=1` in the server process and restart the client.
An already configured opt-in snapshot recorder is required
(`RDR2_RECORD_SNAPSHOTS=1` and an explicit absolute `RDR2_SNAPSHOT_DB`).
History is never exposed over HTTP, including the live HTTP transport.

Find previously recorded telemetry IDs with the local snapshot CLI. Select
two IDs, in increasing order from the same Story Mode producer, and confirm
sharing the derived result locally. Example arguments:

```json
{"before_id":17,"after_id":22,"warnings":false,"confirm":true}
```

`rdr2_compare_history` returns a historical endpoint comparison, never
current state. It cannot enumerate IDs, accept a path, export raw records,
start or capture a recording, poll the game, or modify the database.
Expired and incompatible samples are not reused. Warnings are off by default.
Checkpoint generation stays an explicit offline operation.

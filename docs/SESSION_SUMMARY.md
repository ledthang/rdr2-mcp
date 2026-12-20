# Offline session summary

Given two JSON replay records from the local snapshot store, compare net
changes without running RDR2 or the MCP server:

```
python mcp_server/session_summary.py before.json after.json --warnings
```

Use telemetry, not diagnostic records. Export records using the snapshot store
and select two records with ascending sequences from the same producer. The
report describes endpoints, not events between them. It is historical,
does not write either input, and does not start recording or track sessions.
Warnings are opt-in. The existing bounty field is reported raw; cargo is
unavailable and a legacy zero core does not trigger a warning. No per-state
bounty, pickup history, live validation, or deployment operation is implied.

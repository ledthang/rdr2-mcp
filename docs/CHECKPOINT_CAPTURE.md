# On-demand Story Mode checkpoints

Optional local **stdio** capability. Configure the existing snapshot recorder
with `RDR2_RECORD_SNAPSHOTS=1` and an explicit private absolute
`RDR2_SNAPSHOT_DB`. Set `RDR2_ENABLE_MCP_CHECKPOINTS=1` in the Python server
process and restart the MCP client. There is no HTTP tool, timer, or background
polling. This does not change the recorder's existing on-demand observation
behavior from other live tools.

In Story Mode confirm one capture with `rdr2_capture_checkpoint`, e.g.
`{"label":"Camp before departure","confirm":true}`. Success holds only a
historical snapshot ID and the portable label. `checkpoint_recorded` means
the snapshot was committed; `checkpoint_already_recorded` means the same
producer/sequence sample was already retained. A fresh snapshot, authenticated
and matched to the current game process, is required; no result is retried
automatically. Repeating a request after time passes may select a new sample.

Labels are **not** written into existing snapshots. If you choose to save a
labeled summary copy outside MCP, use the existing offline command:

```
python mcp_server/snapshot_cli.py --db "<configured absolute DB path>" checkpoint <id> --label "Camp before departure"
```

No request can supply a database path or invoke an arbitrary file write. The
database may contain private Story Mode telemetry; use normal snapshot
retention and keep the configured directory private.

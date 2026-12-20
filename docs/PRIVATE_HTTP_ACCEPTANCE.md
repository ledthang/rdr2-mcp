# Private MCPHub acceptance

Use the [operator runbook](RUNBOOK.md#live-http-and-optional-screenshots) to
configure the upstream, preferably over an encrypted tunnel with the Python
MCP endpoint still bound to loopback. Restrict firewall access to the hub
source on direct private LAN deployments; a Host check is not a firewall
rule or encryption. Do not forward the native ASI or GPS sockets.

Verify using a disposable private hub profile with inbound authorization on.
Leave the Python server in offline HTTP mode, without the live opt-in. Use a
new session for each check and record versions and statuses, not credentials.

| Layer | Check | Expected |
| --- | --- | --- |
| Python MCP | Initialize with a missing or wrong bearer | 401 |
| Python MCP | Correct upstream bearer, unlisted Host | 421 |
| Python MCP | Correct upstream bearer, listed Host | Success |
| MCPHub | Missing inbound credential or the upstream Python bearer instead | Authorization denial |
| MCPHub | Hub credential scoped only to a different upstream | Authorization denial |
| MCPHub | Correct credential scoped to this upstream | Initialize, list only the encyclopedia, and call it successfully |

A connection error is not evidence of authorization denial. These checks do
not establish live-game acceptance, OAuth Inspector compatibility, or
authorization behavior on a different hub version or configuration.

# Advisory planning and portable bookmarks

Local stdio only. `rdr2_plan_activity` returns bounded nearby map references
from a fresh Story Mode sample. The optional chapter is caller-declared;
spoilers stay disabled. Distances are XY references, not routes or proven
unlock/spawn locations. The response does not carry candidate coordinates.

To enable `rdr2_create_bookmark`, set `RDR2_ENABLE_BOOKMARKS=1` in the Python
server process and restart the MCP client. Confirm each capture. The tool
returns a versioned portable record with your exact in-game location, so
share it only if intended. There is no disk write, database change, GPS
mutation, background collection, or HTTP exposure.

Missing-material/crafting advice, active cargo/camp integration, and local
bookmark persistence are not implemented by these tools.

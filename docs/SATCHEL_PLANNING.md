# Satchel material comparison

`rdr2_plan_satchel_materials` compares a regular Pearson satchel reference
recipe with player-confirmed counts. Call it over local stdio or explicitly
enabled, authenticated live HTTP. Offline HTTP tool discovery is unchanged.

Supply your current chapter (2 or later), a regular satchel ID, and counts only
for materials you know are available to Pearson. First request the tool with
no counts to see the exact item labels. Example:

```json
{"satchel":"tonics","chapter":2,"confirmed_counts":{"Perfect Deer Pelt":1,"Perfect Elk Pelt":0}}
```

Missing input means unknown, not zero. The calculation is not a native
inventory, cargo, unlock or camp ledger observation. The final satchel is
excluded, and no item locations, writes, or GPS operations are provided.

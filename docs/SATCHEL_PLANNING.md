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


Optional `include_live_context: true` attaches bounded observations from one
fresh authenticated Story Mode sample. It does not change missing quantities
or infer crafting availability. The only material matched from the current
player catalog is Perfect Rabbit Pelt (`rabbit_pelt_perfect`); player inventory
counts are not confirmed Pearson stock. The capped horse pelt stack is reported
separately with no species/quality inference. Experimental camp ledger values
may give a raw observation for the Tonics or Provisions requirement; unsupported
donations and crafting remain unknown. The authoritative `camp_requirement_met`
is still null. The default remains no game read; invalid chapter or counts never
invoke the live path.

Live validation debt: collect a Perfect Rabbit Pelt then compare the reported
catalog count with the satchel and Pearson UI before/after donation. Compare
horse pelt counts at empty, one, and capacity, and leather tools/provisions
upgrade levels on the verified build. Confirm the caller quantities are never
changed by those observations. Validate camp/gunsmith and exact-alias location
hints in game separately; no map transform is activated by these changes.

# Experimental Story Mode ledger provenance

Opt-in `RDR2_ENABLE_EXPERIMENTAL_CAMP=1` reads fixed scalar fields with
ScriptHook's typed `getGlobalPtr(int)` export only after the loaded RDR2.exe
fixed file version numerically matches **1.0.1491.50**. Different versions,
missing metadata/export, or invalid one-based tiers are unavailable. This is
a pinned layout candidate, not live-game validation. There is no memory scan
or lane for caller-selected offsets.

The published [current-build Horseshoe Overlook script](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/camp_horseshoeoverlook.ysc.c#L16099-L16141)
selects direct scalar tier fields within `Global_40.f_4283`. The
[ledger choice mapping](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/camp_horseshoeoverlook.ysc.c#L51958-L51990)
calls those keys, and the UI converts its tier count by subtracting one. The
[ledger data binding](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/camp_horseshoeoverlook.ysc.c#L32567-L32584)
labels the [direct scalar read](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/camp_horseshoeoverlook.ysc.c#L8877-L8880)
`CampMoneyDonated`. Report that value raw, without claiming units or history.
Zero is allowed only when the scoped scalar was read; missing or invalid data
is null. Reference prices are separate from actual donation units.

The [Pearson script](https://github.com/creativewild/rdr2-scripts-decompiled/blob/953155c10ab0809fdcfb287f98650cd7e7eed1c4/1491.50/script_rel/shop_pearson.ysc.c#L25425-L25491)
queries ITEMDATABASE for static recipe requirements, then evaluates state with
separate script predicates. No verified universal ownership/crafting reader
was found. The eight tier fields do not imply completed recipes or donated pelts.
No third-party script code is bundled.

Real-game debt: verify game file version; compare all tier values, then make
one ordinary donation and compare the raw scalar before/after with the Ledger
UI. Verify invalid version/disabled behavior without accessing another build's
globals. This work does not grant approval to launch Online.

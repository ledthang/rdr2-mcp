# Horse cargo attachment coverage

The Story Mode horse snapshot reports at most three physical attachment reads
(left 5, right 6, back 7), for a currently ridden or owned horse only. The
[NativeDB definitions](https://github.com/alloc8or/rdr3-nativedb-data/blob/master/natives.json)
document the fixed output layout of GET_CARRIED_ATTACHED_INFO_FOR_SLOT. A
successful read with a positive entity and model reports raw model and carry
config hashes. For a live nonhuman ped entity the separate native skinning
quality may report low, medium or high; it is not the final pelt item's grade.
Unfilled or ambiguous slots remain unavailable rather than reported empty.

Manual Story Mode debt: compare known deer/rabbit carriers on all three slots,
remove and switch mounts, and compare PED quality to UI. Stacked pelts,
item quality/quantity, reliable species lookup and complete cargo inventory are
not supported by these attachment probes. Keep #37 open for those parts.

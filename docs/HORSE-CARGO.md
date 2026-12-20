# Horse cargo attachment coverage

The Story Mode horse snapshot reports at most three physical attachment reads
(left 5, right 6, back 7), for a currently ridden or owned horse only. The
[NativeDB definitions](https://github.com/alloc8or/rdr3-nativedb-data/blob/master/natives.json)
document the fixed output layout of GET_CARRIED_ATTACHED_INFO_FOR_SLOT. A
successful read with a positive entity and model reports raw model and carry
config hashes. For a live nonhuman ped entity the separate native skinning
quality may report low, medium or high; it is not the final pelt item's grade.
Unfilled or ambiguous slots remain unavailable rather than reported empty.

## Bounded pelt-stack count

The verified current/owned mount can additionally return an observed count
from 0 to 3 via one read-only native call. A null return or number outside the
documented request capacity is unavailable. At 3 the boundary is explicitly
marked; never interpret a capped observation as the total. Attachment slots
and pelt observations are separate and must not be summed into an inventory
total. The existing top-level `coverage: attachments_only` describes the
slot list and remains unchanged for historical replay and session summaries;
the separate `pelt_stack` object has its own validity and cap. Entry identity,
species and grade remain unavailable.

Pinned evidence: [NativeDB API notes](https://github.com/nativewrappers/rdr3-natives/blob/e51f68fa28674baffba9bf2274ea4a37c634af17/PED/GetCarriedPeltSkins.mdx)
document the count return; the [input layout](https://github.com/nativewrappers/rdr3-natives/blob/e51f68fa28674baffba9bf2274ea4a37c634af17/code/structs/HorsePeltOutStruct.c)
and [working invocation](https://github.com/nativewrappers/nativewrappers/blob/35d31a32a8ba1aaa57b88964044408b9810420e9/src/redm/entities/HorsePeltEntries.ts)
agree on the first capacity byte and maximum of three.
The wrapper's 120-byte allocation differs from its 128-byte comment; there
is no dependency on its entry stride or buffer tail. The reader initializes
256 aligned scratch bytes, requests at most three entries, and discards all
buffer contents. The [single-player horse script call](https://github.com/DeepWolf413/additional-native-data/blob/e015b2500b52065252ffbe3c53865fe3cdd3e06c/rdr2/0x6F43C351A5D51E2F.cpp)
corroborates the native's Story Mode use. The reader never inspects globals.

Manual Story Mode debt: compare mounted deer/rabbit attachment slots, then
empty, one added pelt, a stack of three or more, removal and mount changes.
Compare indicated count/cap with the UI, keeping item grade/species as
unknown. Do not claim full cargo inventory coverage.

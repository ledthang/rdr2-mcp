"""Demand-driven catalog comparison; never infer the cause of a count change."""
class InventoryChanges:
    def __init__(self):
        self.previous = None
        self.result = {"state": "unavailable", "changes": [], "coverage": "catalog_only"}

    def observe(self, health, player):
        counts = player.get("inventory") if isinstance(player, dict) else None
        inv_id = player.get("inventory_id") if isinstance(player, dict) else None
        producer = health.get("producer_id")
        seq = health.get("sequence")
        stamp = health.get("captured_at_unix_ms")
        base = {"coverage": "catalog_only", "changes": [],
                "note": "Net observed counts only; purchases, use and save reloads can also change them."}
        if (health.get("state") != "connected" or not producer or type(seq) is not int
                or type(stamp) is not int or type(inv_id) is not int or inv_id <= 0
                or not isinstance(counts, dict) or not counts
                or any(type(v) is not int or v < 0 for v in counts.values())):
            self.previous = None
            self.result = {**base, "state": "unavailable"}
            return self.result
        current = (producer, inv_id, seq, stamp, dict(counts))
        old = self.previous
        if old and current == old:
            return self.result
        self.previous = current
        if (not old or current[:2] != old[:2] or health.get("reconnected")
                or seq <= old[2] or not 0 < stamp - old[3] <= 2000
                or counts.keys() != old[4].keys()):
            self.result = {**base, "state": "baseline", "sequence": seq}
        else:
            self.result = {**base, "state": "observed", "sequence": seq,
                           "changes": [{"item": k, "before": old[4][k], "after": counts[k],
                                        "delta": counts[k] - old[4][k]}
                                       for k in sorted(counts) if counts[k] != old[4][k]]}
        return self.result

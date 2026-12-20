"""Thin user-approved checkpoint entry point; no raw data in MCP result."""
import re

LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,47}")


def capture(bridge, *, label, confirm=False):
    if confirm is not True:
        return {"state": "confirmation_required"}
    if not isinstance(label, str) or not LABEL.fullmatch(label):
        return {"state": "invalid_label"}
    receipt = bridge.get_full_status(checkpoint=True)
    state = receipt["state"]
    if state not in ("checkpoint_recorded", "checkpoint_already_recorded"):
        return {"state": state}
    return {"state": state, "snapshot_id": receipt["snapshot_id"], "historical": True,
            "portable_label": label, "label_saved": False}

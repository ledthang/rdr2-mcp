"""Versioned, read-only reference datasets, independent of runtime SQLite."""

import json
from pathlib import Path


def load_satchels() -> dict:
    """Load the packaged v1 catalog; reject schema drift rather than guessing."""
    path = Path(__file__).resolve().parent / "data" / "satchels.v1.json"
    with path.open(encoding="utf-8") as source:
        dataset = json.load(source)
    if (not isinstance(dataset, dict) or dataset.get("dataset") != "satchels"
            or type(dataset.get("schema_version")) is not int
            or dataset["schema_version"] != 1 or not isinstance(dataset.get("records"), dict)):
        raise ValueError("Unsupported satchels dataset")
    for row in dataset["records"].values():
        if (not isinstance(row, dict)
                or not all(isinstance(row.get(k), str) for k in ("name", "capacity", "camp_requirement"))
                or not isinstance(row.get("requirements"), list)
                or not all(isinstance(item, str) for item in row["requirements"])):
            raise ValueError("Invalid satchel record")
    return dataset["records"]

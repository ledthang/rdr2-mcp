"""Build a deterministic ZIP from staged Windows x64 release inputs."""

import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo


ARCHIVE = "rdr2-mcp-windows-x64.zip"


def package(root: Path, asi: Path, out: Path) -> Path:
    if asi.name != "RDR2_MCP_Bridge.asi":
        raise ValueError("Expected RDR2_MCP_Bridge.asi")
    files = {asi.name: asi, **{name: root / name for name in ("README.md", "LICENSE", "docs/RUNBOOK.md", "docs/RDR2-HASHDATABASE-LICENSE.txt")}}
    server = root / "mcp_server"
    for path in server.iterdir():
        if path.is_file() and (path.suffix == ".py" or path.name in ("requirements.txt", "locations.json")):
            files[f"mcp_server/{path.name}"] = path
    # Ship only reviewed, versioned static datasets, not arbitrary JSON/runtime files.
    for dataset in ("mcp_server/data/satchels.v1.json", "mcp_server/data/horses.v1.json"):
        if not (root / dataset).is_file():
            raise ValueError(f"Missing release input: {dataset}")
        files[dataset] = root / dataset
    for required in ("mcp_server/server.py", "mcp_server/requirements.txt"):
        if required not in files:
            raise ValueError(f"Missing release input: {required}")
    out.mkdir(parents=True, exist_ok=True)
    archive = out / ARCHIVE
    with ZipFile(archive, "w", compression=ZIP_STORED) as bundle:
        for name, path in sorted(files.items()):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, path.read_bytes())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / "SHA256SUMS.txt").write_bytes(f"{digest}  {archive.name}\n".encode("ascii"))
    return archive


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    cli.add_argument("--asi", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    package(args.root, args.asi, args.out)

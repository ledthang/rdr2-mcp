"""Read one authenticated snapshot from the local ASI, without proxies or redirects."""

import http.client
import json
import os
import re

MAX_RESPONSE_BYTES = 17408


def _invalid_number(value):
    raise ValueError(f"Non-finite JSON number: {value}")


def fetch_status(port: int) -> dict | None:
    token = os.environ.get("RDR2_BRIDGE_TOKEN", "")
    if re.fullmatch(r"[0-9a-f]{64}", token) is None:
        return None
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        conn.request("GET", "/status", headers={"Authorization": f"Bearer {token}"})
        with conn.getresponse() as response:
            if response.status != 200 or response.getheader("Content-Type") != "application/json":
                return None
            declared = response.getheader("Content-Length", "")
            if re.fullmatch(r"[0-9]{1,5}", declared) is None:
                return None
            length = int(declared)
            if not 0 < length <= MAX_RESPONSE_BYTES or response.chunked:
                return None
            raw = response.read(length)
            if len(raw) != length:
                return None
            data = json.loads(raw, parse_constant=_invalid_number)
            return data if isinstance(data, dict) else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        conn.close()

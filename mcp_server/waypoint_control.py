"""Opt-in Windows-local GPS control. Never imported by the HTTP MCP pilot."""
import ctypes
import json
import math
import os
import re
import socket
import struct
import time

PORT = 29000
MAX_ID = (1 << 53) - 1
TOKEN_PATTERN = re.compile(r"[0-9a-f]{64}")
EPOCH_PATTERN = re.compile(r"[0-9a-f]{16}")
STATES = {
    "ready", "stale_instance", "disabled", "invalid", "busy", "stale_id",
    "conflict", "queued", "running", "expired", "not_story", "dispatched",
    "unconfirmed", "unknown_id",
}
FRAME = struct.Struct("<4sB64sQQiii")
ROW = struct.Struct("<6I")
LOOPBACK = int.from_bytes(socket.inet_aton("127.0.0.1"), "little")


def token():
    value = os.environ.get("RDR2_WAYPOINT_TOKEN", "")
    bridge = os.environ.get("RDR2_BRIDGE_TOKEN", "")
    if (os.name == "nt" and os.environ.get("RDR2_ENABLE_WAYPOINTS") == "1"
            and TOKEN_PATTERN.fullmatch(value) and TOKEN_PATTERN.fullmatch(bridge)
            and value not in (bridge, os.environ.get("RDR2_MCP_HTTP_TOKEN"))):
        return value
    return None


def encode(op, secret, epoch, request_id, xyz):
    if not TOKEN_PATTERN.fullmatch(secret):
        raise ValueError("invalid token format")
    if op == 0:
        return FRAME.pack(b"RWP1", 0, secret.encode("ascii"), 0, 0, 0, 0, 0)
    if not EPOCH_PATTERN.fullmatch(epoch) or int(epoch, 16) == 0:
        raise ValueError("invalid session epoch")
    if type(request_id) is not int or not 1 <= request_id <= MAX_ID:
        raise ValueError("request_id must be a positive exact JSON integer")
    if op not in (1, 2):
        raise ValueError("invalid operation")
    if any(not math.isfinite(v) or abs(v) > 10000 for v in xyz):
        raise ValueError("coordinates must be finite and within ±10000")
    return FRAME.pack(b"RWP1", op, secret.encode("ascii"), int(epoch, 16),
                      request_id, *(round(v * 100) for v in xyz))


def owned_tcp_row(table, client_port, pid):
    if len(table) < 4:
        return False
    count = int.from_bytes(table[:4], "little")
    if count > (len(table) - 4) // ROW.size:
        return False
    for i in range(count):
        state, local, lp, remote, rp, owner = ROW.unpack_from(table, 4 + i * ROW.size)
        if (state == 5 and owner == pid and local == remote == LOOPBACK
                and socket.ntohs(lp & 0xffff) == PORT
                and socket.ntohs(rp & 0xffff) == client_port):
            return True
    return False


def socket_owned_by_game(sock, pid):
    # Check the established connection's server-side tuple and owning PID
    # before sending the bearer token, not just the owner of the listening port.
    fn = ctypes.WinDLL("iphlpapi", use_last_error=True).GetExtendedTcpTable
    dword = ctypes.c_uint32
    fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(dword), ctypes.c_int,
                   dword, ctypes.c_int, dword]
    fn.restype = dword
    table_size = dword(0)
    for _ in range(3):
        if fn(None, ctypes.byref(table_size), 0, socket.AF_INET, 5, 0) != 122:
            return False
        if not 4 <= table_size.value <= 4 * 1024 * 1024:
            return False
        table = ctypes.create_string_buffer(table_size.value)
        result = fn(table, ctypes.byref(table_size), 0, socket.AF_INET, 5, 0)
        if result == 0:
            return owned_tcp_row(table.raw[:table_size.value], sock.getsockname()[1], pid)
        if result != 122:
            return False
    return False


def exchange(pid, op, epoch="", request_id=0, xyz=(0, 0, 0)):
    secret = token()
    if not secret:
        return {"state": "disabled"}
    if not pid:
        return {"state": "unavailable"}
    try:
        payload = encode(op, secret, epoch, request_id, xyz)
    except (ValueError, TypeError, OverflowError) as e:
        return {"state": "invalid", "note": str(e)}
    attempted = False
    try:
        deadline = time.monotonic() + 1.0
        with socket.create_connection(("127.0.0.1", PORT), timeout=0.35) as sock:
            if not socket_owned_by_game(sock, int(pid)):
                return {"state": "unavailable", "note": "Local socket not owned by RDR2."}
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            sock.settimeout(left)
            attempted = True
            sock.sendall(payload)
            sock.shutdown(socket.SHUT_WR)
            buf = bytearray()
            while len(buf) < 144 and not buf.endswith(b"\n"):
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError
                sock.settimeout(left)
                chunk = sock.recv(144 - len(buf))
                if not chunk:
                    break
                buf.extend(chunk)
            if not buf.endswith(b"\n"):
                raise ValueError("short response")
            reply = json.loads(buf)
            if (not isinstance(reply, dict) or reply.get("state") not in STATES
                    or not isinstance(reply.get("epoch"), str)
                    or not EPOCH_PATTERN.fullmatch(reply["epoch"])
                    or type(reply.get("last_id")) is not int
                    or not 0 <= reply["last_id"] <= MAX_ID):
                raise ValueError("invalid response")
            if op and reply["state"] != "stale_instance" and reply["epoch"] != epoch:
                raise ValueError("wrong response instance")
            if op:
                reply["request_id"] = request_id
            return reply
    except (OSError, ValueError, TypeError):
        if attempted and op == 1:
            return {"state": "unconfirmed", "epoch": epoch, "request_id": request_id,
                    "note": "Submission outcome unknown. Query status; do not resubmit."}
        return {"state": "unavailable"}

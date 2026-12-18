#!/usr/bin/env python3
"""
OrbitPix — Pix-style payment requests settled on Stellar (testnet by default).

Zero dependencies: pure-Python Ed25519 (RFC 8032), StrKey encoding, XDR
transaction building and a Horizon REST client, all on the standard library.

A merchant creates a copy-paste payment code (like Brazil's Pix "copia e
cola") or a SEP-7 URI; a payer pays it with one command; the merchant
verifies settlement by matching amount + memo on Horizon. No SDK, no API
keys, no real funds: testnet accounts are funded by Friendbot.
"""
import argparse
import base64
import hashlib
import json
import os
import secrets
import struct
import sys
import urllib.parse
import urllib.request

HORIZON = os.environ.get("ORBITPIX_HORIZON", "https://horizon-testnet.stellar.org")
FRIENDBOT = os.environ.get("ORBITPIX_FRIENDBOT", "https://friendbot.stellar.org")
NETWORK_PASSPHRASE = os.environ.get(
    "ORBITPIX_NETWORK", "Test SDF Network ; September 2015")
STROOPS = 10_000_000

# ---------------------------------------------------------------- Ed25519 --
_Q = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _xrecover(y):
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = (x * _I) % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = (4 * pow(5, _Q - 2, _Q)) % _Q
_BX = _xrecover(_BY)
_B = (_BX, _BY, 1, (_BX * _BY) % _Q)          # extended coords (X, Y, Z, T)
_IDENTITY = (0, 1, 1, 0)


def _ed_add(P, Q):
    X1, Y1, Z1, T1 = P
    X2, Y2, Z2, T2 = Q
    A = ((Y1 - X1) * (Y2 - X2)) % _Q
    B = ((Y1 + X1) * (Y2 + X2)) % _Q
    C = (2 * _D * T1 * T2) % _Q
    D = (2 * Z1 * Z2) % _Q
    E, F, G, H = (B - A) % _Q, (D - C) % _Q, (D + C) % _Q, (B + A) % _Q
    return (E * F % _Q, G * H % _Q, F * G % _Q, E * H % _Q)


def _ed_double(P):
    X1, Y1, Z1, _ = P
    A = X1 * X1 % _Q
    B = Y1 * Y1 % _Q
    C = 2 * Z1 * Z1 % _Q
    D = (-A) % _Q
    E = ((X1 + Y1) ** 2 - A - B) % _Q
    G, F, H = (D + B) % _Q, (D + B - C) % _Q, (D - B) % _Q
    return (E * F % _Q, G * H % _Q, F * G % _Q, E * H % _Q)


def _scalarmult(P, e):
    Q = _IDENTITY
    while e > 0:
        if e & 1:
            Q = _ed_add(Q, P)
        P = _ed_double(P)
        e >>= 1
    return Q


def _encode_point(P):
    X, Y, Z, _ = P
    zinv = pow(Z, _Q - 2, _Q)
    x, y = X * zinv % _Q, Y * zinv % _Q
    bits = [(y >> i) & 1 for i in range(255)] + [x & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8)) for i in range(32))


def _clamp(h):
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= (1 << 254)
    return a


def ed25519_public_key(seed: bytes) -> bytes:
    return _encode_point(_scalarmult(_B, _clamp(hashlib.sha512(seed).digest())))


def ed25519_sign(seed: bytes, msg: bytes) -> bytes:
    h = hashlib.sha512(seed).digest()
    a = _clamp(h)
    pub = _encode_point(_scalarmult(_B, a))
    r = int.from_bytes(hashlib.sha512(h[32:] + msg).digest(), "little") % _L
    R = _encode_point(_scalarmult(_B, r))
    k = int.from_bytes(hashlib.sha512(R + pub + msg).digest(), "little") % _L
    S = (r + k * a) % _L
    return R + S.to_bytes(32, "little")


# ----------------------------------------------------------------- StrKey --
def _crc16(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def strkey_encode(version: int, payload: bytes) -> str:
    raw = bytes([version]) + payload
    raw += struct.pack("<H", _crc16(raw))
    return base64.b32encode(raw).decode().rstrip("=")


def strkey_decode(s: str):
    s = s.strip().upper()
    raw = base64.b32decode(s + "=" * (-len(s) % 8))
    if struct.pack("<H", _crc16(raw[:-2])) != raw[-2:]:
        raise ValueError("StrKey checksum mismatch")
    return raw[0], raw[1:-2]


def keypair_from_seed(seed: bytes):
    return (strkey_encode(48, ed25519_public_key(seed)),   # G...
            strkey_encode(144, seed))                      # S...


def seed_from_secret(secret: str) -> bytes:
    version, payload = strkey_decode(secret)
    if version != 144 or len(payload) != 32:
        raise ValueError("not a Stellar secret seed (S...)")
    return payload


def raw_public_key(address: str) -> bytes:
    version, payload = strkey_decode(address)
    if version != 48 or len(payload) != 32:
        raise ValueError("not a Stellar account id (G...)")
    return payload


# ------------------------------------------------------------- Horizon REST --
def _http(method, url, data=None):
    import time
    last = None
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"User-Agent": "orbitpix/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")
        except (urllib.error.URLError, ConnectionError, OSError,
                __import__("http.client", fromlist=["x"]).IncompleteRead) as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"network error after retries: {last}")


def fund_with_friendbot(address: str):
    status, body = _http("GET", f"{FRIENDBOT}/?addr={address}")
    if status != 200 and "already funded" not in str(body.get("detail", "")):
        raise RuntimeError(f"friendbot failed ({status}): {body}")
    return body


def get_account(address: str):
    status, body = _http("GET", f"{HORIZON}/accounts/{address}")
    if status != 200:
        raise RuntimeError(f"account lookup failed ({status}): {body}")
    return body


def balance_xlm(address: str) -> str:
    for bal in get_account(address)["balances"]:
        if bal["asset_type"] == "native":
            return bal["balance"]
    return "0"


# ------------------------------------------------------- XDR payment tx ----
def _xdr_muxed(address: str) -> bytes:
    return struct.pack(">i", 0) + raw_public_key(address)   # KEY_TYPE_ED25519


def _xdr_string(s: bytes) -> bytes:
    pad = (-len(s)) % 4
    return struct.pack(">I", len(s)) + s + b"\x00" * pad


def build_payment_tx(source: str, destination: str, amount_xlm: str,
                     memo: str, sequence: int, fee: int = 100) -> bytes:
    stroops = int(round(float(amount_xlm) * STROOPS))
    if stroops <= 0:
        raise ValueError("amount must be positive")
    memo_b = memo.encode()
    if len(memo_b) > 28:
        raise ValueError("memo text is limited to 28 bytes")
    tx = _xdr_muxed(source)
    tx += struct.pack(">I", fee)                 # fee
    tx += struct.pack(">q", sequence)            # seqNum
    tx += struct.pack(">i", 0)                   # preconditions: none
    tx += struct.pack(">i", 1) + _xdr_string(memo_b)   # memo text
    tx += struct.pack(">I", 1)                   # one operation
    tx += struct.pack(">I", 0)                   # op source: none
    tx += struct.pack(">i", 1)                   # PAYMENT
    tx += _xdr_muxed(destination)
    tx += struct.pack(">i", 0)                   # asset: native XLM
    tx += struct.pack(">q", stroops)
    tx += struct.pack(">i", 0)                   # ext v0
    return tx


def sign_envelope(seed: bytes, tx_xdr: bytes) -> str:
    network_id = hashlib.sha256(NETWORK_PASSPHRASE.encode()).digest()
    base = network_id + struct.pack(">i", 2) + tx_xdr   # ENVELOPE_TYPE_TX
    digest = hashlib.sha256(base).digest()
    sig = ed25519_sign(seed, digest)
    hint = ed25519_public_key(seed)[-4:]
    envelope = struct.pack(">i", 2) + tx_xdr
    envelope += struct.pack(">I", 1)             # one signature
    envelope += hint + struct.pack(">I", len(sig)) + sig
    return base64.b64encode(envelope).decode()


def pay(secret: str, destination: str, amount_xlm: str, memo: str):
    seed = seed_from_secret(secret)
    source, _ = keypair_from_seed(seed)
    sequence = int(get_account(source)["sequence"]) + 1
    tx = build_payment_tx(source, destination, amount_xlm, memo, sequence)
    envelope = sign_envelope(seed, tx)
    data = urllib.parse.urlencode({"tx": envelope}).encode()
    status, body = _http("POST", f"{HORIZON}/transactions", data=data)
    if status not in (200, 201):
        raise RuntimeError(f"submit failed ({status}): {json.dumps(body)[:600]}")
    return body  # includes hash, ledger, successful


# ------------------------------------------------------- payment requests --
def make_request(destination: str, amount_xlm: str, memo: str, label: str = ""):
    raw_public_key(destination)  # validate
    payload = {"v": 1, "to": destination, "amount": str(amount_xlm),
               "memo": memo, "label": label}
    body = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    code = f"orbitpix:{body}.{_crc16(body.encode()):04x}"
    uri = ("web+stellar:pay?" + urllib.parse.urlencode(
        {"destination": destination, "amount": amount_xlm,
         "memo": memo, "memo_type": "MEMO_TEXT"}))
    return code, uri


def parse_request(code: str):
    code = code.strip()
    if code.startswith("web+stellar:pay?"):
        q = urllib.parse.parse_qs(code.split("?", 1)[1])
        return {"v": 1, "to": q["destination"][0], "amount": q["amount"][0],
                "memo": q.get("memo", [""])[0], "label": ""}
    if not code.startswith("orbitpix:"):
        raise ValueError("unrecognized payment code")
    body, _, crc = code[len("orbitpix:"):].rpartition(".")
    if f"{_crc16(body.encode()):04x}" != crc:
        raise ValueError("payment code checksum mismatch (typo in copy-paste?)")
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    raw_public_key(payload["to"])
    return payload


def verify_payment(destination: str, amount_xlm: str, memo: str, limit=20):
    """Return the matching payment record, or None. Matches native XLM
    payments to `destination` with exact amount and transaction memo."""
    url = (f"{HORIZON}/accounts/{destination}/payments"
           f"?order=desc&limit={limit}")
    status, body = _http("GET", url)
    if status != 200:
        raise RuntimeError(f"payments lookup failed ({status})")
    want = f"{float(amount_xlm):.7f}"
    for rec in body["_embedded"]["records"]:
        if rec.get("type") != "payment" or rec.get("asset_type") != "native":
            continue
        if rec.get("to") != destination or rec.get("amount") != want:
            continue
        tx_hash = rec["transaction_hash"]
        s2, tx = _http("GET", f"{HORIZON}/transactions/{tx_hash}")
        if s2 == 200 and tx.get("memo_type") == "text" and tx.get("memo") == memo:
            return {"hash": tx_hash, "from": rec["from"], "to": rec["to"],
                    "amount": rec["amount"], "memo": memo,
                    "ledger": tx.get("ledger"),
                    "created_at": tx.get("created_at"),
                    "explorer": f"https://stellar.expert/explorer/testnet/tx/{tx_hash}"}
    return None


# --------------------------------------------------------------------- CLI --
def _secret_from_env_or_file(path=None):
    if os.environ.get("ORBITPIX_SECRET"):
        return os.environ["ORBITPIX_SECRET"]
    if path and os.path.exists(path):
        return open(path).read().strip()
    raise SystemExit("set ORBITPIX_SECRET or pass --secret-file (testnet only!)")


def main(argv=None):
    p = argparse.ArgumentParser(prog="orbitpix", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("keygen", help="generate a testnet keypair")

    f = sub.add_parser("fund", help="fund an account via Friendbot")
    f.add_argument("address")

    b = sub.add_parser("balance")
    b.add_argument("address")

    r = sub.add_parser("request", help="create a Pix-style payment code")
    r.add_argument("destination")
    r.add_argument("amount")
    r.add_argument("--memo", required=True)
    r.add_argument("--label", default="")

    pay_p = sub.add_parser("pay", help="pay a payment code / SEP-7 URI")
    pay_p.add_argument("code")
    pay_p.add_argument("--secret-file")

    v = sub.add_parser("verify", help="verify settlement of a payment code")
    v.add_argument("code")

    args = p.parse_args(argv)

    if args.cmd == "keygen":
        pub, sec = keypair_from_seed(secrets.token_bytes(32))
        print(f"public: {pub}\nsecret: {sec}\n"
              "(testnet only — never commit the secret)")
    elif args.cmd == "fund":
        fund_with_friendbot(args.address)
        print(f"funded {args.address}: {balance_xlm(args.address)} XLM")
    elif args.cmd == "balance":
        print(f"{balance_xlm(args.address)} XLM")
    elif args.cmd == "request":
        code, uri = make_request(args.destination, args.amount,
                                 args.memo, args.label)
        print(f"copy-paste code:\n{code}\n\nSEP-7 URI (QR-ready):\n{uri}")
    elif args.cmd == "pay":
        req = parse_request(args.code)
        result = pay(_secret_from_env_or_file(args.secret_file),
                     req["to"], req["amount"], req["memo"])
        print(f"paid {req['amount']} XLM to {req['to']}\n"
              f"tx: {result['hash']}\nledger: {result['ledger']}")
    elif args.cmd == "verify":
        req = parse_request(args.code)
        found = verify_payment(req["to"], req["amount"], req["memo"])
        print(json.dumps(found, indent=2) if found else "not settled yet")
        return 0 if found else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

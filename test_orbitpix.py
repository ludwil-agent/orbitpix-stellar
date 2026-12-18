#!/usr/bin/env python3
"""Offline unit tests: RFC 8032 vector, StrKey, payment codes, XDR shape."""
import orbitpix as op


def test_rfc8032_vector():
    seed = bytes.fromhex(
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    pub = op.ed25519_public_key(seed)
    assert pub.hex() == ("d75a980182b10ab7d54bfed3c964073a"
                         "0ee172f3daa62325af021a68f707511a")
    sig = op.ed25519_sign(seed, b"")
    assert sig.hex() == ("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974"
                         "d873e065224901555fb8821590a33bacc61e39701cf9b46b"
                         "d25bf5f0595bbe24655141438e7a100b")


def test_strkey_roundtrip():
    pub, sec = op.keypair_from_seed(bytes(range(32)))
    assert pub.startswith("G") and len(pub) == 56
    assert sec.startswith("S") and len(sec) == 56
    assert op.seed_from_secret(sec) == bytes(range(32))
    assert op.raw_public_key(pub) == op.ed25519_public_key(bytes(range(32)))
    bad = pub[:-1] + ("A" if pub[-1] != "A" else "B")
    try:
        op.raw_public_key(bad)
        raise AssertionError("checksum should have failed")
    except Exception:
        pass


def test_payment_code_roundtrip():
    pub, _ = op.keypair_from_seed(bytes(range(32)))
    code, uri = op.make_request(pub, "12.34", "order-42", "label")
    req = op.parse_request(code)
    assert req["to"] == pub and req["amount"] == "12.34" and req["memo"] == "order-42"
    req2 = op.parse_request(uri)
    assert req2["to"] == pub and req2["memo"] == "order-42"
    try:
        op.parse_request(code[:-1] + "0")
        raise AssertionError("crc should have failed")
    except ValueError:
        pass


def test_tx_shape():
    src, _ = op.keypair_from_seed(bytes(range(32)))
    dst, _ = op.keypair_from_seed(bytes(range(32, 64)))
    tx = op.build_payment_tx(src, dst, "1.5", "order-42", sequence=123)
    # 1.5 XLM = 15,000,000 stroops must appear as int64 in the XDR
    assert (15_000_000).to_bytes(8, "big") in tx
    env = op.sign_envelope(bytes(range(32)), tx)
    import base64
    raw = base64.b64decode(env)
    assert raw[:4] == (2).to_bytes(4, "big")  # ENVELOPE_TYPE_TX


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok {name}")
    print("all tests passed")

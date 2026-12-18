#!/usr/bin/env python3
"""End-to-end OrbitPix demo on Stellar testnet (no real funds).

Creates a merchant + a customer, funds both via Friendbot, issues a
Pix-style payment code, pays it, and verifies settlement on Horizon.
Secrets are ephemeral, generated in memory, and never written to disk.
"""
import secrets
import time

import orbitpix as op


def main():
    merchant_pub, _ = op.keypair_from_seed(secrets.token_bytes(32))
    customer_seed = secrets.token_bytes(32)
    customer_pub, customer_sec = op.keypair_from_seed(customer_seed)

    print(f"merchant: {merchant_pub}")
    print(f"customer: {customer_pub}")
    print("funding both accounts via Friendbot (testnet)...")
    op.fund_with_friendbot(merchant_pub)
    op.fund_with_friendbot(customer_pub)
    print(f"merchant balance: {op.balance_xlm(merchant_pub)} XLM")
    print(f"customer balance: {op.balance_xlm(customer_pub)} XLM")

    memo = f"order-{int(time.time()) % 100000}"
    code, uri = op.make_request(merchant_pub, "1.5", memo,
                                label="Tabua personalizada")
    print(f"\npayment code (copia e cola):\n{code}")
    print(f"\nSEP-7 URI:\n{uri}")

    print("\ncustomer pays the code...")
    req = op.parse_request(code)
    result = op.pay(customer_sec, req["to"], req["amount"], req["memo"])
    print(f"tx hash: {result['hash']}")
    print(f"ledger:  {result['ledger']}  successful: {result['successful']}")

    print("\nmerchant verifies settlement...")
    receipt = op.verify_payment(req["to"], req["amount"], req["memo"])
    assert receipt, "payment not found on Horizon"
    for k, v in receipt.items():
        print(f"  {k}: {v}")
    print(f"\nmerchant balance now: {op.balance_xlm(merchant_pub)} XLM")
    print("OK — settled on Stellar testnet.")


if __name__ == "__main__":
    main()

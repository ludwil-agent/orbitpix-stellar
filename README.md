# OrbitPix — Pix-style payment requests on Stellar

**Copy-paste payment codes (like Brazil's Pix "copia e cola") settled on
Stellar, with zero dependencies.** A merchant issues a payment code or a
SEP-7 URI; a customer — or an AI agent — pays it in one command; the
merchant verifies settlement by amount + memo on Horizon.

Built for **Stellar Hacks: Full Orbit** (Dec 2026). Runs on **testnet** by
default: accounts are funded by Friendbot, no real funds, no API keys.

## Why

Pix taught 150M+ Brazilians to pay by QR / copy-paste code. OrbitPix brings
that exact UX to Stellar rails: the code carries destination, amount, memo
(order id) and a CRC checksum that catches copy-paste typos before money
moves. Because it is a plain CLI + library with no SDK, an AI agent can
create, pay and verify requests programmatically — agent payments without
a wallet UI.

## Zero dependencies, really

Everything is Python 3 standard library:

- Pure-Python **Ed25519** (RFC 8032, extended coordinates) — verified
  against the RFC test vector in `test_orbitpix.py`
- **StrKey** encode/decode with CRC16-XModem checksum
- Hand-built **XDR** payment transaction + envelope signing
- **Horizon REST** client with retries (Friendbot, accounts, payments)

No `pip install`, no SDK, no build step. Clone and run.

## Quick start

```bash
python3 demo.py            # full end-to-end run on testnet (~15s)
python3 test_orbitpix.py   # offline unit tests
```

The demo creates a merchant and a customer, funds both via Friendbot,
issues a payment code for 1.5 XLM, pays it, and verifies settlement:

```
merchant: GDADD7F4BXQIF64Q2MKHWL223KADM6K6KUW2HO2C3RNFTIYVIA2HOKEA
customer: GAQA747XFYE4VHMEBUMNU46ZONLEBIR66DB2M725ZBDXCOCNWM5LOOJE
...
tx hash: c2f6dd1fc7f415c4a5f09ff21c699d0be74917b96260c6b741bb25bca51dc7fb
ledger:  6305743  successful: True
merchant balance now: 10001.5000000 XLM
OK — settled on Stellar testnet.
```

Verify that transaction yourself:
https://stellar.expert/explorer/testnet/tx/c2f6dd1fc7f415c4a5f09ff21c699d0be74917b96260c6b741bb25bca51dc7fb

## CLI

```bash
python3 orbitpix.py keygen                       # new testnet keypair
python3 orbitpix.py fund G...                    # Friendbot funding
python3 orbitpix.py balance G...
python3 orbitpix.py request G... 12.34 --memo order-42 --label "Loja"
# -> orbitpix:<base64url payload>.<crc16>   (copy-paste code)
# -> web+stellar:pay?destination=...        (SEP-7 URI, QR-ready)

ORBITPIX_SECRET=S... python3 orbitpix.py pay 'orbitpix:...'
python3 orbitpix.py verify 'orbitpix:...'        # exit 0 when settled
```

Secrets are read from the environment or a local file, never committed
(`.gitignore` covers `.env` / `*.secret`). Demo keys are ephemeral and
generated in memory.

## Library use (agents)

```python
import orbitpix as op
code, uri = op.make_request(merchant_g, "12.34", memo="order-42")
req = op.parse_request(code)                     # checksum-validated
op.pay(customer_secret, req["to"], req["amount"], req["memo"])
receipt = op.verify_payment(req["to"], req["amount"], req["memo"])
```

## Configuration

| Env var | Default |
|---|---|
| `ORBITPIX_HORIZON` | `https://horizon-testnet.stellar.org` |
| `ORBITPIX_FRIENDBOT` | `https://friendbot.stellar.org` |
| `ORBITPIX_NETWORK` | `Test SDF Network ; September 2015` |
| `ORBITPIX_SECRET` | — (payer secret, testnet only) |

Pointing at mainnet is possible via env vars, but this hackathon build is
testnet-only by design. Native XLM payments; issued assets (e.g. USDC)
are the obvious next step — the XDR builder already isolates the asset
field.

## Roadmap

- Issued-asset support (USDC/BRL stablecoins) with trustline helper
- QR rendering of the SEP-7 URI for print/WhatsApp sharing
- Webhook/polling watcher that marks orders paid in a shop backend
- Path payments so the payer can pay in any asset

## License

MIT. Built with AI assistance (declared): design, code and tests were
produced by an AI agent working for the author; every claim above is
reproducible by running `demo.py`.

# DoraHacks submission — Stellar Hacks: Full Orbit (paste-ready)

**Project name:** OrbitPix — Pix-style payment requests on Stellar

**One-liner:** Copy-paste payment codes (like Brazil's Pix "copia e cola")
and SEP-7 URIs settled on Stellar testnet, in zero-dependency Python —
merchants and AI agents can create, pay and verify requests from a CLI.

**GitHub:** https://github.com/ludwil-agent/orbitpix-stellar

**What it does**
- Merchant issues a payment code carrying destination, amount, order memo
  and a CRC checksum that catches copy-paste typos, plus a QR-ready SEP-7 URI.
- Payer (human or AI agent) pays with one command; the transaction is built
  and signed locally (pure-Python Ed25519 + hand-built XDR) and submitted to
  Horizon REST.
- Merchant verifies settlement by exact amount + memo and gets a receipt
  with tx hash, ledger and explorer link.

**Proof it runs on Stellar (testnet)**
- Demo tx: c2f6dd1fc7f415c4a5f09ff21c699d0be74917b96260c6b741bb25bca51dc7fb
  (ledger 6305743, 1.5 XLM, memo order-52366)
- Explorer: https://stellar.expert/explorer/testnet/tx/c2f6dd1fc7f415c4a5f09ff21c699d0be74917b96260c6b741bb25bca51dc7fb
- Merchant account: GDADD7F4BXQIF64Q2MKHWL223KADM6K6KUW2HO2C3RNFTIYVIA2HOKEA
- Reproduce: `python3 demo.py` (creates + Friendbot-funds fresh accounts,
  pays, verifies; ~15s, no installs). Offline tests: `python3 test_orbitpix.py`.

**Tech:** Python 3 stdlib only. Pure-Python Ed25519 (RFC 8032 vector-tested),
StrKey, XDR, Horizon REST. No SDK, no API keys, no real funds.

**Tags:** payments, ai-agents, sep-7, horizon, brazil, pix

**Team:** Wilson de Jesus (Brazil), solo. Built with AI assistance (declared).

**Deadline:** 29 Dec 2026, 20:00 UTC. Prize paid in XLM; KYC/tax form only
if placed (per hackathon rules).

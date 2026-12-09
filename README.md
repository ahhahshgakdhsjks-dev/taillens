# TailLens — Solana Long-Tail Due-Diligence Agent

> **Long Tail: a CoinGecko API Hackathon on Solana** (Superteam Earn) · Track: **AI Agents**
> Built 9 Dec 2026, during the hackathon window (1–15 Dec 2026).

TailLens is a rule-based agent that turns **live CoinGecko data** into
plain-language due-diligence memos for Solana long-tail tokens. Every number
in a memo cites the endpoint it came from, and every score shows its formula.
No LLM, no invented numbers, no paid key needed for the core modes.

## What it does

| Command | What it does | Key needed? |
|---|---|---|
| `python3 agent.py brief` | Daily Solana brief: SOL price, top Solana-ecosystem coins, biggest movers, trending coins | No |
| `python3 agent.py check <coin>` | Due-diligence memo + 0–100 score for one coin (name, symbol or id) | No |
| `python3 agent.py scan` | Largest Solana-ecosystem moves in the last 24h | No |
| `python3 agent.py onchain <solana address>` | Full onchain check: GT Score, mint/freeze authority, top pools, holder concentration | Yes — free Analyst/Demo key |

Plus a **web UI** (`web/index.html`): live SOL price, clickable Solana-ecosystem
table, trending coins, and the same due-diligence check in the browser.
Open it directly or serve it: `python3 -m http.server` inside `web/`.
The web UI uses keyless endpoints only — it never contains an API key.

## Quick start

```bash
cd taillens
python3 agent.py brief
python3 agent.py check jito
python3 agent.py scan
```

No dependencies beyond Python 3.10+ standard library. No install step.

Optional — unlock onchain mode with a **free** key (no payment, no card):

```bash
cp .env.example .env   # then paste your key
# Analyst key: fill https://tally.so/r/4arjxO BEFORE 12 Dec 2026 23:59 UTC
#   -> set COINGECKO_API_KEY in .env
# ...or free Demo key from https://www.coingecko.com/en/api/pricing
#   -> set COINGECKO_DEMO_KEY in .env
python3 agent.py onchain So11111111111111111111111111111111111111112
```

## How CoinGecko API is used

Keyless endpoints (verified live 9 Dec 2026, no key):

- `GET /simple/price?ids=solana` — SOL price, 24h change, market cap
- `GET /coins/markets?category=solana-ecosystem` — top Solana-ecosystem coins
- `GET /search` + `GET /coins/{id}` — resolve a coin and fetch market data
- `GET /coins/{id}/market_chart?days=30` — 30-day price range (volatility factor)
- `GET /search/trending` — trending coins

With an Analyst/Demo key (onchain mode):

- `GET /onchain/networks/solana/tokens/{address}/info` — GT Score, mint/freeze authority
- `GET /onchain/networks/solana/tokens/{address}?include=top_pools` — top pools
- `GET /onchain/networks/solana/tokens/{address}/top_holders` — holder concentration

Note (found while building): CoinGecko's onchain endpoints return HTTP 401
without a key, and `/coins/top_gainers_losers` is Pro-only — so TailLens
computes movers itself from `/coins/markets` rows instead of calling them.
Nothing is faked when an endpoint is unavailable: the agent says so.

## How Solana is used

- All data is Solana-focused: the `solana-ecosystem` category, SOL itself,
  and (with a key) Solana onchain token data via network id `solana`
  (`/onchain/networks/solana/...`), including wallet-relevant holder and pool data.
- The memos answer the question every Solana trader actually asks — "is this
  long-tail token safe to touch?" — with onchain risk factors (mint/freeze
  authority, holder concentration, pool liquidity) when a key is present.

## How the score works (transparent formula)

Start at 50 (neutral). Full formula in [`scoring.py`](scoring.py):

- Size: up to +15 (market cap tiers) / −5 (micro-cap)
- Liquidity: up to +15 / −10 (24h volume ÷ market cap)
- 30-day stability: up to +10 / −15 (price range from the market chart)
- Momentum shock: up to −10 (|24h move| ≥ 30%)
- Distance from ATH: +5 / −10
- Supply overhang: +5 / −5 (circulating share of total supply)

Verdict bands: ≥70 WATCH · 45–69 CAUTION · <45 AVOID / HIGH RISK.
**Scores are TailLens' own computation, not CoinGecko fields, and not
financial advice.** Each memo lists every factor with its points.

## Screenshots

![TailLens web UI — Solana ecosystem table, live CoinGecko data](screenshots/01-web-ecosystem.png)

![TailLens web UI — due-diligence check for Jito, 45/100 CAUTION](screenshots/02-web-check-jito.png)

![TailLens CLI — daily brief](screenshots/03-cli-brief.png)

![TailLens CLI — onchain check for Wrapped SOL, 70/100 WATCH](screenshots/04-cli-onchain.png)

## Attribution

Market data powered by [CoinGecko API](https://www.coingecko.com/en/api).
Built for Long Tail: a CoinGecko API Hackathon on Solana (Superteam Earn).

## Demo video

Script: [`../DRAFT-VIDEO.md`](../DRAFT-VIDEO.md) (under 3 minutes).

#!/usr/bin/env python3
"""TailLens — Solana Long-Tail Due-Diligence Agent (CoinGecko Long Tail Hackathon).

AI Agents track. A rule-based agent: it fetches live CoinGecko data, scores
it with a transparent formula (see scoring.py), and writes a plain-language
memo where every number cites its source endpoint. No LLM, no invented
numbers, no paid key needed for the core modes.

Usage:
  python3 agent.py brief [--n 10] [--out FILE]     Solana ecosystem daily brief
  python3 agent.py check <coin id | symbol | name>  due-diligence memo for one coin
  python3 agent.py scan [--n 20]                    biggest Solana-ecosystem movers
  python3 agent.py onchain <solana token address>   full onchain check (needs API key)

API keys (optional, never commit them — see .env.example):
  COINGECKO_API_KEY   Pro/Analyst key (claim free: https://tally.so/r/4arjxO
                      before 12 Dec 2026 23:59 UTC) — unlocks onchain endpoints.
  COINGECKO_DEMO_KEY  Free Demo API key (free signup, no card).
Without any key the brief/check/scan modes still work on keyless endpoints.
"""

import argparse
import datetime
import os
import sys

from coingecko import CoinGeckoClient, CoinGeckoError, solana_ecosystem
from scoring import score_coin_market, score_onchain_token

ATTRIBUTION = "Market data powered by CoinGecko API."
DISCLAIMER = ("TailLens scores are computed by TailLens from public CoinGecko "
              "data using the formula shown in the memo. They are not "
              "CoinGecko fields, not financial advice, and not a buy/sell signal.")


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def money(n):
    if n is None:
        return "n/a"
    if abs(n) >= 1e9:
        return f"${n/1e9:,.2f}B"
    if abs(n) >= 1e6:
        return f"${n/1e6:,.2f}M"
    if abs(n) >= 1e3:
        return f"${n/1e3:,.1f}K"
    return f"${n:,.2f}"


def fmt_price(p):
    if p is None:
        return "n/a"
    if p >= 1000:
        return f"${p:,.2f}"
    if p >= 10:
        return f"${p:,.2f}"
    if p >= 1:
        return f"${p:,.4f}"
    return f"${p:,.6g}"


def fmt_pct(x):
    return "n/a" if x is None else f"{x:+.2f}%"


def resolve_coin(client, query):
    """Resolve a symbol/name/id to a CoinGecko coin id (keyless /search)."""
    q = query.strip().lower()
    try:
        res = client.search(q)
        for c in res.get("coins", []):
            if c["id"] == q or c["symbol"].lower() == q or c["name"].lower() == q:
                return c["id"]
        if res.get("coins"):
            return res["coins"][0]["id"]
    except CoinGeckoError:
        pass
    return q  # fall back: treat the query itself as the id


def cmd_brief(client, n=10, out=None):
    sol = client.simple_price("solana")["solana"]
    eco = solana_ecosystem(client, per_page=50)
    trending = client.trending()
    movers = sorted(eco, key=lambda r: r.get("price_change_percentage_24h") or 0)
    gainers, losers = movers[-3:][::-1], movers[:3]

    lines = [f"# TailLens Daily Brief — Solana Long Tail",
             f"_Generated {utcnow()} · {ATTRIBUTION}_", "",
             "## Solana (SOL)",
             f"- Price: ${sol['usd']:,.2f} · 24h: {fmt_pct(sol.get('usd_24h_change'))} · "
             f"Market cap: {money(sol.get('usd_market_cap'))}",
             f"  Source: `GET /simple/price?ids=solana`", "",
             f"## Top {n} Solana-ecosystem coins by market cap",
             f"Source: `GET /coins/markets?category=solana-ecosystem` (stablecoins excluded).",
             "",
             "| # | Coin | Price | 24h | 7d | MCap | 24h Vol |",
             "|---|------|-------|-----|----|------|---------|"]
    for i, r in enumerate(eco[:n], 1):
        lines.append(f"| {i} | {r['name']} ({r['symbol'].upper()}) | "
                     f"{fmt_price(r['current_price'])} | {fmt_pct(r.get('price_change_percentage_24h'))} | "
                     f"{fmt_pct(r.get('price_change_percentage_7d_in_currency'))} | "
                     f"{money(r.get('market_cap'))} | {money(r.get('total_volume'))} |")
    lines += ["", "## Biggest movers in the Solana ecosystem (24h)",
              "Computed by TailLens from the same /coins/markets rows above — "
              "no separate movers endpoint needed.",
              "", "### Gainers"]
    for r in gainers:
        lines.append(f"- {r['name']} ({r['symbol'].upper()}): "
                     f"{fmt_pct(r.get('price_change_percentage_24h'))} at {fmt_price(r['current_price'])}")
    lines.append("### Losers")
    for r in losers:
        lines.append(f"- {r['name']} ({r['symbol'].upper()}): "
                     f"{fmt_pct(r.get('price_change_percentage_24h'))} at {fmt_price(r['current_price'])}")
    lines += ["", "## Trending coins (CoinGecko search trends)",
              "Source: `GET /search/trending`."]
    for item in trending.get("coins", [])[:5]:
        d = item["item"]
        lines.append(f"- {d['name']} ({d['symbol']}) — rank #{d.get('market_cap_rank', 'n/a')}, "
                     f"price ${d.get('data', {}).get('price', 'n/a')}")
    lines += ["", f"_{DISCLAIMER}_"]
    text = "\n".join(lines)
    if out:
        with open(out, "w") as f:
            f.write(text + "\n")
        print(f"Wrote {out}")
    print(text)
    return text


def cmd_check(client, query, out=None):
    coin_id = resolve_coin(client, query)
    coin = client.coin(coin_id)
    md = coin.get("market_data", {})
    row = {"market_cap": md.get("market_cap", {}).get("usd"),
           "total_volume": md.get("total_volume", {}).get("usd"),
           "current_price": md.get("current_price", {}).get("usd"),
           "price_change_percentage_24h": md.get("price_change_percentage_24h"),
           "price_change_percentage_7d_in_currency": md.get("price_change_percentage_7d"),
           "ath": md.get("ath", {}).get("usd"),
           "circulating_supply": md.get("circulating_supply"),
           "total_supply": md.get("total_supply")}
    chart = client.market_chart(coin_id, days=30).get("prices", [])
    score, verdict, reasons, extra = score_coin_market(row, chart)

    lines = [f"# TailLens Due-Diligence Memo — {coin.get('name')} ({coin.get('symbol', '').upper()})",
             f"_Generated {utcnow()} · CoinGecko id `{coin_id}` · {ATTRIBUTION}_", "",
             f"## Verdict: {score}/100 — {verdict}", "",
             "## The numbers (live CoinGecko data)",
             f"- Price: {fmt_price(row['current_price'])} · 24h: {fmt_pct(row['price_change_percentage_24h'])} · "
             f"7d: {fmt_pct(row['price_change_percentage_7d_in_currency'])}",
             f"- Market cap: {money(row['market_cap'])} · 24h volume: {money(row['total_volume'])} · "
             f"Volume/mcap: {extra['vol_mcap_ratio']:.1%}",
             f"- All-time high: {money(row['ath'])} · 30d price range: "
             f"{extra['vol_30d_range_pct']:.1f}% (from market chart)" if extra['vol_30d_range_pct'] is not None else "- 30d range: n/a",
             f"- Circulating supply: {row['circulating_supply']:,.0f} / total {row['total_supply']:,.0f}" if row['total_supply'] else "- Supply: n/a",
             "  Sources: `GET /coins/{id}` and `GET /coins/{id}/market_chart?days=30`", "",
             "## How the score was computed (transparent formula)",
             "Start at 50 (neutral). Each factor moves the score — see scoring.py."]
    for r in reasons:
        lines.append(f"- {r}")
    lines += ["",
              "## What this does NOT tell you",
              "- This memo uses market data only. It cannot see the team, the code, "
              "or off-chain news. A high score is not a buy signal.",
              "- For a Solana token by contract address, run `onchain <address>` "
              "with an Analyst API key — it checks mint/freeze authority, "
              "GT Score, top pools and holder concentration.",
              "", f"_{DISCLAIMER}_"]
    text = "\n".join(lines)
    if out:
        with open(out, "w") as f:
            f.write(text + "\n")
        print(f"Wrote {out}")
    print(text)
    return text


def cmd_scan(client, n=20):
    eco = solana_ecosystem(client, per_page=100)
    movers = sorted(eco, key=lambda r: abs(r.get("price_change_percentage_24h") or 0),
                    reverse=True)[:n]
    print(f"# TailLens Scan — largest Solana-ecosystem moves, 24h ({utcnow()})")
    print("Source: GET /coins/markets?category=solana-ecosystem · "
          "ranked by TailLens on |24h %|.")
    print(f"{'Coin':28} {'Price':>14} {'24h':>9} {'7d':>9} {'MCap':>12}")
    for r in movers:
        print(f"{r['name'][:26]:28} {fmt_price(r['current_price']):>14} "
              f"{fmt_pct(r.get('price_change_percentage_24h')):>9} "
              f"{fmt_pct(r.get('price_change_percentage_7d_in_currency')):>9} "
              f"{money(r.get('market_cap')):>12}")
    print(f"\n{ATTRIBUTION} {DISCLAIMER}")


def cmd_onchain(client, address):
    if client.tier == "public (no key)":
        print("Onchain check needs an API key: CoinGecko returns HTTP 401 for "
              "onchain endpoints without one (verified 2026-12-09).")
        print("Get one free — no payment, no card:")
        print("  1. Long Tail Analyst key (best): fill https://tally.so/r/4arjxO")
        print("     BEFORE 12 Dec 2026 23:59 UTC, then set COINGECKO_API_KEY=<key>")
        print("  2. Free Demo key: sign up at https://www.coingecko.com/en/api/pricing")
        print("     (Demo plan, free), then set COINGECKO_DEMO_KEY=<key>")
        print("Until then, use `brief`, `check <coin>` and `scan` — they work with no key.")
        return
    info = client.onchain_token_info(address)
    token = client.onchain_token(address)
    try:
        holders = client.onchain_top_holders(address)
    except CoinGeckoError as e:
        holders = None
        print(f"(note: top holders unavailable: {e})")
    score, verdict, reasons = score_onchain_token(info, token, holders)
    attr = info.get("data", {}).get("attributes", {})
    print(f"# TailLens Onchain Memo — {attr.get('name', address)} "
          f"({attr.get('symbol', '')})")
    print(f"_Generated {utcnow()} · network solana · {ATTRIBUTION}_")
    print(f"\n## Verdict: {score}/100 — {verdict}\n")
    print(f"- Address: `{address}`")
    print(f"- GT Score: {attr.get('gt_score', 'n/a')} · Decimals: {attr.get('decimals', 'n/a')}")
    print(f"- Coingecko rank: {attr.get('coingecko_rank', 'n/a')}")
    print("\n## How the score was computed")
    for r in reasons:
        print(f"- {r}")
    print(f"\n_{DISCLAIMER}_")
    print("Sources: GET /onchain/networks/solana/tokens/{address}/info, "
          "GET /onchain/networks/solana/tokens/{address}?include=top_pools, "
          "GET .../top_holders")


def main():
    ap = argparse.ArgumentParser(prog="agent.py", description="TailLens agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("brief"); p.add_argument("--n", type=int, default=10)
    p.add_argument("--out", default=None)
    p = sub.add_parser("check"); p.add_argument("query"); p.add_argument("--out", default=None)
    p = sub.add_parser("scan"); p.add_argument("--n", type=int, default=20)
    p = sub.add_parser("onchain"); p.add_argument("address")
    args = ap.parse_args()

    client = CoinGeckoClient()
    print(f"[TailLens] CoinGecko API tier: {client.tier}", file=sys.stderr)
    try:
        if args.cmd == "brief":
            cmd_brief(client, args.n, args.out)
        elif args.cmd == "check":
            cmd_check(client, args.query, args.out)
        elif args.cmd == "scan":
            cmd_scan(client, args.n)
        elif args.cmd == "onchain":
            cmd_onchain(client, args.address)
    except CoinGeckoError as e:
        print(f"CoinGecko API error: {e}", file=sys.stderr)
        if e.needs_key:
            print("This endpoint needs an API key. Claim the free Analyst key "
                  "at https://tally.so/r/4arjxO before 12 Dec 2026 23:59 UTC.",
                  file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

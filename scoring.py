"""TailLens scoring engine — deterministic, explainable, no LLM needed.

Every score is computed from live CoinGecko numbers with the formula shown
next to it. Nothing is invented: if a datapoint is missing, the factor is
skipped and the report says so. Scores are TailLens' own computation, NOT
CoinGecko fields (per Builder Kit rule 5).
"""

import math


def _pct(a, b):
    return None if not b else (a - b) / b * 100


def score_coin_market(market_row, chart_prices):
    """Due-diligence score (0-100, higher = healthier) for a coin from
    /coins/markets row + /market_chart prices. Returns (score, verdict, reasons)."""
    reasons = []
    score = 50.0  # neutral start; every factor moves it with a stated weight

    mcap = market_row.get("market_cap") or 0
    vol = market_row.get("total_volume") or 0
    chg24 = market_row.get("price_change_percentage_24h") or 0
    chg7 = market_row.get("price_change_percentage_7d_in_currency") or 0
    ath = market_row.get("ath") or 0
    price = market_row.get("current_price") or 0
    circ = market_row.get("circulating_supply") or 0
    total = market_row.get("total_supply") or 0

    # 1. Size tier (max +15): bigger market cap = more battle-tested.
    if mcap >= 1_000_000_000:
        score += 15; reasons.append(f"+15 size: market cap ${mcap:,.0f} (>= $1B)")
    elif mcap >= 100_000_000:
        score += 10; reasons.append(f"+10 size: market cap ${mcap:,.0f} ($100M-$1B)")
    elif mcap >= 10_000_000:
        score += 5; reasons.append(f"+5 size: market cap ${mcap:,.0f} ($10M-$100M)")
    else:
        score -= 5; reasons.append(f"-5 size: market cap ${mcap:,.0f} (< $10M, thin)")

    # 2. Liquidity: 24h volume vs market cap (max +15 / -10).
    ratio = (vol / mcap) if mcap else 0
    if ratio >= 0.10:
        score += 15; reasons.append(f"+15 liquidity: 24h volume/mcap {ratio:.1%} (healthy trading)")
    elif ratio >= 0.03:
        score += 8; reasons.append(f"+8 liquidity: 24h volume/mcap {ratio:.1%}")
    elif ratio >= 0.01:
        score += 2; reasons.append(f"+2 liquidity: 24h volume/mcap {ratio:.1%} (low)")
    else:
        score -= 10; reasons.append(f"-10 liquidity: 24h volume/mcap {ratio:.1%} (very thin — hard to exit)")

    # 3. Volatility: 30-day range from chart (max -15).
    vol_score = None
    if chart_prices and len(chart_prices) > 10:
        prices = [p[1] for p in chart_prices if p[1] > 0]
        lo, hi = min(prices), max(prices)
        swing = (hi - lo) / lo * 100 if lo else 0
        vol_score = swing
        if swing <= 20:
            score += 10; reasons.append(f"+10 stability: 30d range {swing:.1f}% (calm)")
        elif swing <= 50:
            score += 3; reasons.append(f"+3 stability: 30d range {swing:.1f}%")
        elif swing <= 100:
            score -= 5; reasons.append(f"-5 volatility: 30d range {swing:.1f}%")
        else:
            score -= 15; reasons.append(f"-15 volatility: 30d range {swing:.1f}% (extreme swings)")
    else:
        reasons.append("0 volatility: no 30d chart data available (factor skipped)")

    # 4. Momentum shock: |24h move| (max -10).
    if abs(chg24) >= 30:
        score -= 10; reasons.append(f"-10 momentum: 24h move {chg24:+.1f}% (sharp move — check why)")
    elif abs(chg24) >= 15:
        score -= 5; reasons.append(f"-5 momentum: 24h move {chg24:+.1f}%")
    else:
        reasons.append(f"0 momentum: 24h move {chg24:+.1f}% (normal)")

    # 5. Drawdown from ATH (max -10).
    if ath and price:
        dd = (price - ath) / ath * 100
        if dd >= -20:
            score += 5; reasons.append(f"+5 ATH: {dd:.1f}% from all-time high (near ATH)")
        elif dd >= -70:
            reasons.append(f"0 ATH: {dd:.1f}% from all-time high")
        else:
            score -= 10; reasons.append(f"-10 ATH: {dd:.1f}% from all-time high (deep drawdown)")
    else:
        reasons.append("0 ATH: no ATH data (factor skipped)")

    # 6. Supply overhang (max -5): low circulating share = future dilution.
    if total and circ:
        share = circ / total * 100
        if share >= 80:
            score += 5; reasons.append(f"+5 supply: {share:.0f}% of total supply circulating")
        elif share >= 50:
            reasons.append(f"0 supply: {share:.0f}% of total supply circulating")
        else:
            score -= 5; reasons.append(f"-5 supply: only {share:.0f}% circulating — dilution risk")

    score = max(0, min(100, round(score)))
    if score >= 70:
        verdict = "WATCH — looks healthy on these factors"
    elif score >= 45:
        verdict = "CAUTION — mixed signals, dig deeper before acting"
    else:
        verdict = "AVOID / HIGH RISK — several red flags at once"
    return score, verdict, reasons, {"vol_30d_range_pct": vol_score,
                                     "vol_mcap_ratio": round(ratio, 4)}


def score_onchain_token(info, token_data, holders):
    """Due-diligence score for a Solana token by contract address.
    Uses CoinGecko onchain Token Info + top pools + top holders.
    Requires API key (Analyst). Returns (score, verdict, reasons)."""
    reasons = []
    score = 50.0
    attr = (info or {}).get("attributes", {})
    gt = attr.get("gt_score")
    if gt is not None:
        pts = round((gt / 100) * 20 - 10)  # GT 0-100 -> -10..+10
        score += pts
        reasons.append(f"{pts:+d} GT Score: {gt}/100 (CoinGecko trust score)")
    else:
        reasons.append("0 GT Score: not available (factor skipped)")

    for field, label in (("mint_authority", "mint authority"),
                         ("freeze_authority", "freeze authority")):
        val = attr.get(field)
        if val in (None, "", "11111111111111111111111111111111"):
            score += 10
            reasons.append(f"+10 {label}: renounced/none (cannot mint/freeze at will)")
        else:
            score -= 10
            reasons.append(f"-10 {label}: still live ({str(val)[:12]}...) — owner can change supply")

    pools = (token_data or {}).get("data", {}).get("attributes", {}) \
        if isinstance(token_data, dict) else {}
    # top_pools live under included data when include=top_pools is used
    liq = None
    try:
        top = token_data["data"]["relationships"]["top_pools"]["data"]
        liq = None  # liquidity lives in included pool objects; handled by caller
    except Exception:
        pass
    if liq:
        reasons.append(f"liquidity: ${liq:,.0f}")
    else:
        reasons.append("0 liquidity: top-pool liquidity not returned (factor skipped)")

    top10 = None
    try:
        h = holders["data"]["attributes"]["top_holders"]
        top10 = sum(float(x.get("percentage", 0) or 0) for x in h[:10])
    except Exception:
        top10 = None
    if top10 is not None:
        if top10 <= 30:
            score += 10; reasons.append(f"+10 holders: top 10 hold {top10:.1f}% (distributed)")
        elif top10 <= 60:
            reasons.append(f"0 holders: top 10 hold {top10:.1f}%")
        else:
            score -= 15; reasons.append(f"-15 holders: top 10 hold {top10:.1f}% (concentrated — dump risk)")
    else:
        reasons.append("0 holders: holder data not available (factor skipped)")

    score = max(0, min(100, round(score)))
    verdict = ("WATCH — looks healthy on these factors" if score >= 70 else
               "CAUTION — mixed signals, dig deeper before acting" if score >= 45 else
               "AVOID / HIGH RISK — several red flags at once")
    return score, verdict, reasons

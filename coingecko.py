"""TailLens — CoinGecko client with graceful degradation.

Three tiers, no paid key required to run:
  * No key   -> CoinGecko public (Demo) API, keyless endpoints only:
                /simple/price, /coins/markets, /search, /search/trending,
                /coins/{id}, /coins/{id}/market_chart, /coins/categories.
                Onchain endpoints return 401 without a key — the client
                reports that honestly instead of inventing data.
  * Demo key -> free CoinGecko Demo API key (free signup, no card):
                header x-cg-demo-api-key, same public base URL.
                Unlocks more endpoints within Demo-plan limits.
  * Pro key   -> Analyst key claimed free via the Long Tail access form
                (https://tally.so/r/4arjxO, before 12 Dec 2026 23:59 UTC):
                header x-cg-pro-api-key, base https://pro-api.coingecko.com/api/v3.
                Unlocks onchain token info / pools / holders / megafilter.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request


def _load_dotenv():
    """Load COINGECKO_* keys from a .env file next to this module (stdlib only).

    The README flow is `cp .env.example .env` then paste the key, so the
    client must honour that file — environment variables still win.
    """
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    try:
        with open(env_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key, value = key.strip(), value.strip().strip('"').strip("'")
                if key.startswith("COINGECKO_") and value:
                    os.environ.setdefault(key, value)
    except OSError:
        pass


_load_dotenv()

PUBLIC_BASE = "https://api.coingecko.com/api/v3"
PRO_BASE = "https://pro-api.coingecko.com/api/v3"

STABLE_IDS = {"tether", "usd-coin", "dai", "usds", "ethena-usde",
              "first-digital-usd", "paypal-usd", "true-usd", "frax",
              "circle-usyc", "ethena-staked-usde", "ondo-us-dollar-yield",
              "blackrock-usd-institutional-digital-liquidity-fund",
              "global-dollar", "usd1-wlfi"}
STABLE_SYMBOLS = {"USYC", "SUSDE", "USDY", "USDG", "USD1", "BUIDL", "USDE"}


class CoinGeckoError(Exception):
    def __init__(self, message, status=None, needs_key=False):
        super().__init__(message)
        self.status = status
        self.needs_key = needs_key


class CoinGeckoClient:
    def __init__(self, pro_key=None, demo_key=None, timeout=20):
        self.pro_key = pro_key or os.environ.get("COINGECKO_API_KEY", "")
        self.demo_key = demo_key or os.environ.get("COINGECKO_DEMO_KEY", "")
        self.timeout = timeout
        if self.pro_key:
            self.base = PRO_BASE
            self.headers = {"x-cg-pro-api-key": self.pro_key,
                            "Accept": "application/json"}
            self.tier = "pro (Analyst)"
        elif self.demo_key:
            self.base = PUBLIC_BASE
            self.headers = {"x-cg-demo-api-key": self.demo_key,
                            "Accept": "application/json"}
            self.tier = "demo"
        else:
            self.base = PUBLIC_BASE
            self.headers = {"Accept": "application/json"}
            self.tier = "public (no key)"

    def get(self, path, params=None):
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=self.headers)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")[:300]
                if e.code == 429 and attempt < 2:
                    time.sleep(10 * (attempt + 1))
                    continue
                needs_key = e.code in (401, 403) or "PRO API" in body
                raise CoinGeckoError(
                    f"CoinGecko {path} -> HTTP {e.code}: {body}",
                    status=e.code, needs_key=needs_key)
            except urllib.error.URLError as e:
                raise CoinGeckoError(f"Network error calling {path}: {e}")

    # ---- keyless endpoints (verified working 2026-12-09, no key) ----
    def simple_price(self, ids, vs="usd"):
        return self.get("/simple/price", {"ids": ids, "vs_currencies": vs,
                                          "include_24hr_change": "true",
                                          "include_market_cap": "true"})

    def markets(self, category=None, per_page=50, page=1, order="market_cap_desc"):
        params = {"vs_currency": "usd", "order": order, "per_page": per_page,
                  "page": page, "price_change_percentage": "24h,7d",
                  "sparkline": "false"}
        if category:
            params["category"] = category
        return self.get("/coins/markets", params)

    def search(self, query):
        return self.get("/search", {"query": query})

    def trending(self):
        return self.get("/search/trending")

    def coin(self, coin_id):
        return self.get(f"/coins/{coin_id}",
                        {"localization": "false", "tickers": "false",
                         "market_data": "true", "community_data": "false",
                         "developer_data": "false"})

    def market_chart(self, coin_id, days=30):
        return self.get(f"/coins/{coin_id}/market_chart",
                        {"vs_currency": "usd", "days": days})

    def categories(self):
        return self.get("/coins/categories")

    # ---- onchain endpoints (need Demo key at minimum; full on Analyst) ----
    def onchain_token_info(self, address, network="solana"):
        return self.get(f"/onchain/networks/{network}/tokens/{address}/info")

    def onchain_token(self, address, network="solana"):
        return self.get(f"/onchain/networks/{network}/tokens/{address}",
                        {"include": "top_pools"})

    def onchain_token_price(self, addresses, network="solana"):
        return self.get(
            f"/onchain/simple/networks/{network}/token_price/{addresses}",
            {"include_24hr_change": "true", "include_market_cap": "true"})

    def onchain_trending_pools(self, network="solana"):
        return self.get(f"/onchain/networks/{network}/trending_pools",
                        {"include": "base_token,dex", "page": 1})

    def onchain_top_holders(self, address, network="solana"):
        return self.get(
            f"/onchain/networks/{network}/tokens/{address}/top_holders")

    def onchain_megafilter(self, networks="solana", min_liquidity=50000):
        return self.get("/onchain/pools/megafilter",
                        {"networks": networks, "checks": "good_gt_score",
                         "min_liquidity_usd": min_liquidity,
                         "sort": "volume_usd_24h_desc", "limit": 20})


def solana_ecosystem(client, per_page=50, exclude_stables=True):
    """Top Solana-ecosystem coins by market cap (keyless endpoint)."""
    rows = client.markets(category="solana-ecosystem",
                          per_page=per_page, page=1)
    if exclude_stables:
        def is_stable(r):
            if r["id"] in STABLE_IDS:
                return True
            # pegged $1 tokens the category also lists (USDG, USDY, USD1, BUIDL...)
            price = r.get("current_price") or 0
            chg = abs(r.get("price_change_percentage_24h") or 0)
            if 0.995 <= price <= 1.005 and chg < 0.1:
                return True
            if r.get("symbol", "").lower().startswith("usd"):
                return True
            if r.get("symbol", "").upper() in STABLE_SYMBOLS:
                return True
            if "dollar yield" in r.get("name", "").lower():
                return True
            return False
        rows = [r for r in rows if not is_stable(r)]
    return rows

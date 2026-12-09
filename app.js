/* TailLens web UI — keyless CoinGecko public API only. Never put an API key in client code. */
const BASE = "https://api.coingecko.com/api/v3";
const STABLES = new Set(["tether", "usd-coin", "dai", "usds", "ethena-usde",
  "first-digital-usd", "paypal-usd", "true-usd", "frax",
  "global-dollar", "ondo-us-dollar-yield", "circle-usyc", "usd1-wlfi",
  "blackrock-usd-institutional-digital-liquidity-fund", "ethena-staked-usde",
  "usdg", "usdy"]);
// Stable/RWA coins that slip through by id — filter by symbol too.
const STABLE_SYMBOLS = new Set(["USDT", "USDC", "DAI", "USDS", "USDE", "SUSDE",
  "FDUSD", "PYUSD", "TUSD", "FRAX", "USDG", "USDY", "USYC", "USD1", "BUIDL"]);
const $ = (s) => document.querySelector(s);

async function cg(path) {
  const r = await fetch(BASE + path);
  if (!r.ok) throw new Error("CoinGecko " + r.status);
  return r.json();
}
const money = (n) => {
  if (n == null) return "n/a";
  if (Math.abs(n) >= 1e9) return "$" + (n / 1e9).toFixed(2) + "B";
  if (Math.abs(n) >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
  if (Math.abs(n) >= 1e3) return "$" + (n / 1e3).toFixed(1) + "K";
  return "$" + n.toFixed(2);
};
const pct = (x) => (x == null ? "n/a" : (x >= 0 ? "+" : "") + x.toFixed(2) + "%");
const cls = (x) => (x == null ? "" : x >= 0 ? "up" : "down");

/* Scoring mirrors scoring.py so the web memo matches the CLI memo. */
function scoreCoin(row, prices) {
  let score = 50; const reasons = [];
  const mcap = row.market_cap || 0, vol = row.total_volume || 0;
  if (mcap >= 1e9) { score += 15; reasons.push("+15 size: market cap " + money(mcap) + " (>= $1B)"); }
  else if (mcap >= 1e8) { score += 10; reasons.push("+10 size: market cap " + money(mcap) + " ($100M–$1B)"); }
  else if (mcap >= 1e7) { score += 5; reasons.push("+5 size: market cap " + money(mcap) + " ($10M–$100M)"); }
  else { score -= 5; reasons.push("−5 size: market cap " + money(mcap) + " (< $10M, thin)"); }
  const ratio = mcap ? vol / mcap : 0;
  if (ratio >= 0.10) { score += 15; reasons.push("+15 liquidity: 24h volume/mcap " + (ratio * 100).toFixed(1) + "% (healthy trading)"); }
  else if (ratio >= 0.03) { score += 8; reasons.push("+8 liquidity: 24h volume/mcap " + (ratio * 100).toFixed(1) + "%"); }
  else if (ratio >= 0.01) { score += 2; reasons.push("+2 liquidity: 24h volume/mcap " + (ratio * 100).toFixed(1) + "% (low)"); }
  else { score -= 10; reasons.push("−10 liquidity: 24h volume/mcap " + (ratio * 100).toFixed(1) + "% (very thin — hard to exit)"); }
  if (prices && prices.length > 10) {
    const vals = prices.map((p) => p[1]).filter((v) => v > 0);
    const swing = (Math.max(...vals) - Math.min(...vals)) / Math.min(...vals) * 100;
    if (swing <= 20) { score += 10; reasons.push("+10 stability: 30d range " + swing.toFixed(1) + "% (calm)"); }
    else if (swing <= 50) { score += 3; reasons.push("+3 stability: 30d range " + swing.toFixed(1) + "%"); }
    else if (swing <= 100) { score -= 5; reasons.push("−5 volatility: 30d range " + swing.toFixed(1) + "%"); }
    else { score -= 15; reasons.push("−15 volatility: 30d range " + swing.toFixed(1) + "% (extreme swings)"); }
  } else reasons.push("0 volatility: no 30d chart data (factor skipped)");
  const chg24 = row.price_change_percentage_24h || 0;
  if (Math.abs(chg24) >= 30) { score -= 10; reasons.push("−10 momentum: 24h move " + pct(chg24) + " (sharp move — check why)"); }
  else if (Math.abs(chg24) >= 15) { score -= 5; reasons.push("−5 momentum: 24h move " + pct(chg24)); }
  else reasons.push("0 momentum: 24h move " + pct(chg24) + " (normal)");
  if (row.ath && row.current_price) {
    const dd = (row.current_price - row.ath) / row.ath * 100;
    if (dd >= -20) { score += 5; reasons.push("+5 ATH: " + dd.toFixed(1) + "% from all-time high (near ATH)"); }
    else if (dd >= -70) reasons.push("0 ATH: " + dd.toFixed(1) + "% from all-time high");
    else { score -= 10; reasons.push("−10 ATH: " + dd.toFixed(1) + "% from all-time high (deep drawdown)"); }
  }
  if (row.total_supply && row.circulating_supply) {
    const share = row.circulating_supply / row.total_supply * 100;
    if (share >= 80) { score += 5; reasons.push("+5 supply: " + share.toFixed(0) + "% of total supply circulating"); }
    else if (share < 50) { score -= 5; reasons.push("−5 supply: only " + share.toFixed(0) + "% circulating — dilution risk"); }
    else reasons.push("0 supply: " + share.toFixed(0) + "% of total supply circulating");
  }
  score = Math.max(0, Math.min(100, Math.round(score)));
  const verdict = score >= 70 ? "WATCH — looks healthy on these factors"
    : score >= 45 ? "CAUTION — mixed signals, dig deeper before acting"
    : "AVOID / HIGH RISK — several red flags at once";
  return { score, verdict, reasons, ratio };
}

async function loadSol() {
  try {
    const d = await cg("/simple/price?ids=solana&vs_currencies=usd&include_24hr_change=true&include_market_cap=true");
    const s = d.solana;
    $("#sol").innerHTML = `<span class="price">$${s.usd.toLocaleString()}</span>
      <span class="${cls(s.usd_24h_change)}">${pct(s.usd_24h_change)} (24h)</span>
      <span class="muted">MCap ${money(s.usd_market_cap)}</span>`;
  } catch (e) { $("#sol").textContent = "Could not load SOL price (CoinGecko rate limit?). Try again in a minute."; }
}

async function loadEco() {
  try {
    const rows = (await cg("/coins/markets?vs_currency=usd&category=solana-ecosystem&order=market_cap_desc&per_page=50&page=1&price_change_percentage=24h,7d"))
      .filter((r) => !STABLES.has(r.id) && !STABLE_SYMBOLS.has((r.symbol || "").toUpperCase()));
    $("#eco tbody").innerHTML = rows.slice(0, 15).map((r, i) =>
      `<tr data-id="${r.id}" data-name="${r.name}"><td>${i + 1}</td><td><b>${r.name}</b> <span class="muted">${r.symbol.toUpperCase()}</span></td>
      <td>$${Number(r.current_price).toLocaleString(undefined, { maximumSignificantDigits: 6 })}</td>
      <td class="${cls(r.price_change_percentage_24h)}">${pct(r.price_change_percentage_24h)}</td>
      <td class="${cls(r.price_change_percentage_7d_in_currency)}">${pct(r.price_change_percentage_7d_in_currency)}</td>
      <td>${money(r.market_cap)}</td><td>${money(r.total_volume)}</td></tr>`).join("");
    document.querySelectorAll("#eco tbody tr").forEach((tr) =>
      tr.addEventListener("click", () => runCheck(tr.dataset.id, tr.dataset.name)));
  } catch (e) { $("#eco tbody").innerHTML = `<tr><td colspan="7">Could not load data (CoinGecko rate limit?). Try again in a minute.</td></tr>`; }
}

async function loadTrending() {
  try {
    const d = await cg("/search/trending");
    $("#trending").innerHTML = d.coins.slice(0, 5).map((c) =>
      `<li><b>${c.item.name}</b> (${c.item.symbol}) — rank #${c.item.market_cap_rank ?? "n/a"}</li>`).join("");
  } catch (e) { $("#trending").innerHTML = "<li>Could not load trending coins.</li>"; }
}

async function runCheck(query, displayName) {
  const memo = $("#memo");
  memo.innerHTML = `<p class="muted">Checking <b>${query}</b> — fetching live CoinGecko data…</p>`;
  try {
    const s = await cg("/search?query=" + encodeURIComponent(query));
    const hit = s.coins.find((c) => c.id === query.toLowerCase() || c.symbol.toLowerCase() === query.toLowerCase())
      || s.coins[0];
    if (!hit) throw new Error("Coin not found: " + query);
    const [coin, chart] = await Promise.all([
      cg(`/coins/${hit.id}?localization=false&tickers=false&market_data=true&community_data=false&developer_data=false`),
      cg(`/coins/${hit.id}/market_chart?vs_currency=usd&days=30`),
    ]);
    const md = coin.market_data;
    const row = { market_cap: md.market_cap.usd, total_volume: md.total_volume.usd,
      current_price: md.current_price.usd, price_change_percentage_24h: md.price_change_percentage_24h,
      price_change_percentage_7d_in_currency: md.price_change_percentage_7d,
      ath: md.ath.usd, circulating_supply: md.circulating_supply, total_supply: md.total_supply };
    const { score, verdict, reasons, ratio } = scoreCoin(row, chart.prices);
    const badge = score >= 70 ? "good" : score >= 45 ? "warn" : "bad";
    memo.innerHTML = `<h3>${coin.name} (${coin.symbol.toUpperCase()}) — <span class="badge ${badge}">${score}/100 · ${verdict}</span></h3>
      <p>Price <b>$${Number(row.current_price).toLocaleString(undefined, { maximumSignificantDigits: 6 })}</b> ·
      24h <span class="${cls(row.price_change_percentage_24h)}">${pct(row.price_change_percentage_24h)}</span> ·
      7d <span class="${cls(row.price_change_percentage_7d_in_currency)}">${pct(row.price_change_percentage_7d_in_currency)}</span><br>
      Market cap ${money(row.market_cap)} · 24h volume ${money(row.total_volume)} · Volume/mcap ${(ratio * 100).toFixed(1)}% ·
      ATH ${money(row.ath)}<br>
      <span class="muted">Sources: CoinGecko <code>GET /coins/${hit.id}</code> + <code>GET /coins/${hit.id}/market_chart?days=30</code></span></p>
      <h4>How the score was computed</h4>
      <ul>${reasons.map((r) => `<li>${r}</li>`).join("")}</ul>
      <p class="muted">TailLens scores are computed by TailLens from public CoinGecko data using the formula in <code>scoring.py</code>. Not financial advice. For a Solana token by contract address, use the CLI onchain mode with a free Analyst key.</p>`;
  } catch (e) {
    memo.innerHTML = `<p class="bad">Check failed: ${e.message}. If this is a rate limit, wait a minute and retry.</p>`;
  }
}

$("#check-form").addEventListener("submit", (e) => {
  e.preventDefault();
  runCheck($("#query").value.trim());
});
loadSol(); loadEco(); loadTrending();

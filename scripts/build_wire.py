#!/usr/bin/env python3
"""
Frog Finance Morning Wire generator (stdlib-only, Python 3.10+).
Covers:
  1. Pump.fun & PumpSwap Macro Tape (DeFiLlama + DexScreener + GeckoTerminal; zero pump.fun scraping)
  2. Office Noun Multi-Chain Coins ($OFFICENOUN on Solana, $OFFICEDESK on Robinhood Chain / BNB / Base / Ethereum, + token roster)
  3. Cross-Chain Office Noun NFTs & Streets (Tezos objkt/TzKT + Ethereum RPC + Anybody Street; text/data only, zero artist art near coins)

Writes:
  - wire/YYYY-MM-DD/{data.json,index.html,email.html,email.txt,post.txt}
  - wire/index.html
  - wire/latest.json
  - wire/feed.xml   (RSS 2.0 for email/readers)
  - wire/feed.json  (JSON Feed 1.1 for agents/Sparrow)
"""
from __future__ import annotations
import json, os, urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape as esc
from pathlib import Path
from build_discovery import article, day, breadcrumbs

ROOT = Path(os.environ.get("FF_SITE_ROOT", Path(__file__).resolve().parents[1])).resolve()
WIRE = ROOT / "wire"
WIRE.mkdir(parents=True, exist_ok=True)
SITE_URL = "https://frogfinance.fun"
UA = {"User-Agent": "FrogFinanceWire/1.0", "Accept": "application/json,*/*"}

ETH_WALLET = "0xcd55ec2f939f1f21df03771b8658a53d7d3d485d"
TURF_CONTRACT = "0x55d89273143de3de00822c9271dbcbd9b44b44c6"
INV_CONTRACT = "0x59468516a8259058bad1ca5f8f4bff190d30e066"

OFFICIAL_DESKS = [
    {
        "id": "solana",
        "chain": "Solana",
        "ticker": "$OFFICENOUN",
        "venue": "pump.fun / PumpSwap",
        "role": "Original Main Desk",
        "address": "8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu",
        "explorer": "https://solscan.io/token/8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu",
        "launchpad": "https://officenoun.xyz/market/floor/?coin=8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu",
        "note": "Graduated to PumpSwap (two-sided SOL pool).",
        "gecko_net": None,
    },
    {
        "id": "robinhood",
        "chain": "Robinhood Chain",
        "ticker": "$OFFICEDESK",
        "venue": "Pons / Uniswap",
        "role": "Desk 01",
        "address": "0xAf3316C86C926D21CE0D256c5f3DAB212d187248",
        "explorer": "https://robinhoodchain.blockscout.com/token/0xAf3316C86C926D21CE0D256c5f3DAB212d187248",
        "launchpad": "https://ponsfamily.com/launchpad/0xAf3316C86C926D21CE0D256c5f3DAB212d187248",
        "note": "Separate from Solana; not bridged. Copycats exist on chain.",
        "gecko_net": None,
    },
    {
        "id": "bnb",
        "chain": "BNB Chain",
        "ticker": "$OFFICEDESK",
        "venue": "Flap",
        "role": "Desk 02",
        "address": "0x5E66Fd62679aD783FCBA41a7165A985231A17777",
        "explorer": "https://bscscan.com/token/0x5E66Fd62679aD783FCBA41a7165A985231A17777",
        "launchpad": "https://flap.sh/bnb/0x5E66Fd62679aD783FCBA41a7165A985231A17777",
        "note": "Check the current curve and fee terms on Flap.",
        "gecko_net": "bsc",
    },
    {
        "id": "base",
        "chain": "Base",
        "ticker": "$OFFICEDESK",
        "venue": "Clanker / Uniswap",
        "role": "Desk 03",
        "address": "0xF96cf55B53FAF7075c8B90a40f4d663E46C1CCCc",
        "explorer": "https://basescan.org/token/0xF96cf55B53FAF7075c8B90a40f4d663E46C1CCCc",
        "launchpad": "https://www.clanker.world/clanker/0xF96cf55B53FAF7075c8B90a40f4d663E46C1CCCc",
        "note": "Separate from Solana; not bridged. Copycats exist on chain.",
        "gecko_net": "base",
    },
    {
        "id": "ethereum",
        "chain": "Ethereum",
        "ticker": "$OFFICEDESK",
        "venue": "Uniswap",
        "role": "Desk 04",
        "address": "0x6c42F53da48E1BE0E58a6fCB09dB8f5c26375141",
        "explorer": "https://etherscan.io/token/0x6c42F53da48E1BE0E58a6fCB09dB8f5c26375141",
        "launchpad": "https://etherscan.io/token/0x6c42F53da48E1BE0E58a6fCB09dB8f5c26375141",
        "note": "Separate from Solana; not bridged.",
        "gecko_net": "eth",
    },
]

BELLWETHERS = {
    "PUMP": "pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn",
    "FARTCOIN": "9BB6NFEcjBCtnNLFko2FqVQBq8HHM13kCyYcdQbgpump",
    "MOODENG": "ED5nyyWEzpPPiWimP8vYm7sD7TD3LAt3Q3gRTWHzPJBY",
    "CHILLGUY": "Df6yfrKC8kZE3KNkrHERKzAetSxbrWeniQfyJY4Jpump",
    "ACT": "GJAFwWjJ3vnTsrQVabjBVK2TYB1YtRCQXRDfDgUnpump",
    "PNUT": "2qEHjDLDLbuBgRYvsxhc5D6uDWAivNFZGan56P1tpump",
}

def get_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def rpc_call(url: str, method: str, params: list, timeout: int = 15):
    req = urllib.request.Request(
        url,
        data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
        headers={"Content-Type": "application/json", **UA},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")).get("result")

def fmt_usd(v: float | None, decimals: int = 2) -> str:
    if v is None:
        return "—"
    a = abs(v)
    if a >= 1e9:
        return f"${v/1e9:.2f}B"
    if a >= 1e6:
        return f"${v/1e6:.2f}M"
    if a >= 1e3:
        return f"${v/1e3:.2f}K"
    return f"${v:,.{decimals}f}"

def fmt_price(v: float | None) -> str:
    if v is None:
        return "—"
    if v >= 1:
        return f"${v:,.2f}"
    if v >= 0.01:
        return f"${v:.4f}"
    if v >= 0.0001:
        return f"${v:.6f}"
    return f"${v:.8f}"

def fmt_pct(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:+.1f}%"

def fetch_live_wire() -> tuple[dict, dict]:
    out = {"fetched_utc": datetime.now(timezone.utc).isoformat()}
    try:
        out["staff"] = get_json("https://officenoun.fun/data/staff.json")
    except Exception:
        out["staff"] = {"staff": []}
    try:
        out["market_coins"] = get_json("https://officenoun.xyz/market/coins.json")
    except Exception:
        out["market_coins"] = {"coins": []}

    # Batch Solana roster via DexScreener
    sol_mints = [c["mint"] for c in out["market_coins"].get("coins", []) if c.get("mint")]
    if "8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu" not in sol_mints:
        sol_mints.insert(0, "8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu")
    sol_pairs = {}
    for i in range(0, len(sol_mints), 30):
        batch = sol_mints[i : i + 30]
        try:
            rows = get_json("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(batch))
            for p in rows:
                addr = (p.get("baseToken") or {}).get("address")
                sol_pairs.setdefault(addr, []).append({
                    "dexId": p.get("dexId"),
                    "pairAddress": p.get("pairAddress"),
                    "base": (p.get("baseToken") or {}).get("symbol"),
                    "quote": (p.get("quoteToken") or {}).get("symbol"),
                    "priceUsd": float(p["priceUsd"]) if p.get("priceUsd") else None,
                    "mcap": p.get("marketCap") or p.get("fdv"),
                    "vol24h": (p.get("volume") or {}).get("h24") or 0.0,
                    "liqUsd": (p.get("liquidity") or {}).get("usd") or 0.0,
                    "chg24h": (p.get("priceChange") or {}).get("h24"),
                    "chg1h": (p.get("priceChange") or {}).get("h1"),
                    "txns24h": (p.get("txns") or {}).get("h24") or {},
                    "url": p.get("url"),
                })
        except Exception:
            pass
    out["sol_dexscreener"] = sol_pairs

    # EVM desks
    out["evm_desks"] = {}
    for d in OFFICIAL_DESKS:
        if d["id"] == "solana":
            continue
        entry = {"address": d["address"], "chain": d["chain"], "venue": d["venue"]}
        try:
            ds = get_json(f"https://api.dexscreener.com/latest/dex/tokens/{d['address']}")
            entry["dexscreener"] = (ds.get("pairs") or [])[:2]
        except Exception:
            entry["dexscreener"] = []
        if d["gecko_net"]:
            try:
                gt = get_json(f"https://api.geckoterminal.com/api/v2/networks/{d['gecko_net']}/tokens/{d['address']}")
                entry["gecko"] = (gt.get("data") or {}).get("attributes") or {}
            except Exception:
                entry["gecko"] = {}
        out["evm_desks"][d["id"]] = entry

    # Bellwethers
    out["pump_bellwethers"] = {}
    try:
        rows = get_json("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(BELLWETHERS.values()))
        by_addr = {}
        for p in rows:
            a = (p.get("baseToken") or {}).get("address")
            by_addr.setdefault(a, []).append(p)
        for sym, addr in BELLWETHERS.items():
            ps = sorted(by_addr.get(addr, []), key=lambda x: ((x.get("liquidity") or {}).get("usd") or 0), reverse=True)
            if ps:
                p = ps[0]
                out["pump_bellwethers"][sym] = {
                    "mint": addr,
                    "dexId": p.get("dexId"),
                    "priceUsd": float(p["priceUsd"]) if p.get("priceUsd") else None,
                    "mcap": p.get("marketCap") or p.get("fdv"),
                    "vol24h": (p.get("volume") or {}).get("h24") or 0,
                    "liqUsd": (p.get("liquidity") or {}).get("usd") or 0,
                    "chg24h": (p.get("priceChange") or {}).get("h24"),
                    "url": p.get("url"),
                }
    except Exception:
        pass

    # Macro spot & DeFiLlama Pump
    try:
        out["spot_prices"] = get_json("https://coins.llama.fi/prices/current/coingecko:solana,coingecko:ethereum,coingecko:binancecoin,coingecko:tezos,coingecko:bitcoin").get("coins", {})
    except Exception:
        out["spot_prices"] = {}
    for key, url in [
        ("pump_fees", "https://api.llama.fi/summary/fees/pump?dataType=dailyFees"),
        ("pumpswap_dex", "https://api.llama.fi/summary/dexs/pumpswap?dataType=dailyVolume"),
        ("pump_all_dex", "https://api.llama.fi/summary/dexs/pump?dataType=dailyVolume"),
    ]:
        try:
            j = get_json(url)
            out[key] = {k: j.get(k) for k in ("name", "total24h", "total48hto24h", "total7d", "total30d", "totalAllTime", "change_1d", "change_7d")}
        except Exception:
            out[key] = {}

    # Clean trending pools (liq >= $20k, vol >= $100k to filter dust-pool wash tape)
    trend_clean = []
    try:
        gt_trend = get_json("https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page=1&include=dex,base_token")
        dex_map = {x["id"]: (x.get("attributes") or {}).get("name") for x in gt_trend.get("included", []) if x.get("type") == "dex"}
        tok_map = {x["id"]: (x.get("attributes") or {}) for x in gt_trend.get("included", []) if x.get("type") == "token"}
        for p in gt_trend.get("data", []):
            a = p.get("attributes") or {}
            liq = float(a.get("reserve_in_usd") or 0)
            vol = float((a.get("volume_usd") or {}).get("h24") or 0)
            dex_id = ((p.get("relationships") or {}).get("dex") or {}).get("data", {}).get("id", "")
            bt_id = ((p.get("relationships") or {}).get("base_token") or {}).get("data", {}).get("id", "")
            bt = tok_map.get(bt_id, {})
            if liq >= 20000 and vol >= 100000:
                trend_clean.append({
                    "name": a.get("name"),
                    "symbol": bt.get("symbol"),
                    "mint": bt.get("address"),
                    "dex": dex_map.get(dex_id, dex_id),
                    "priceUsd": float(a["base_token_price_usd"]) if a.get("base_token_price_usd") else None,
                    "fdv": float(a["fdv_usd"]) if a.get("fdv_usd") else None,
                    "vol24h": vol,
                    "liqUsd": liq,
                    "chg24h": float((a.get("price_change_percentage") or {}).get("h24") or 0),
                    "traders24h": ((a.get("transactions") or {}).get("h24") or {}).get("unique_traders"),
                    "pool": a.get("address"),
                })
    except Exception:
        pass
    out["solana_trending"] = trend_clean[:10]

    # On-chain ETH / BSC / Base / Tezos wallet verification
    pad = "000000000000000000000000" + ETH_WALLET[2:].lower()
    onchain = {}
    try:
        eth_rpc = "https://ethereum-rpc.publicnode.com"
        onchain["turf_balance"] = int(rpc_call(eth_rpc, "eth_call", [{"to": TURF_CONTRACT, "data": "0x70a08231" + pad}, "latest"]), 16)
        onchain["inv_3674_owner"] = "0x" + rpc_call(eth_rpc, "eth_call", [{"to": INV_CONTRACT, "data": "0x6352211e" + format(3674, "064x")}, "latest"])[-40:].lower()
        onchain["eth_balance"] = round(int(rpc_call(eth_rpc, "eth_getBalance", [ETH_WALLET, "latest"]), 16) / 1e18, 6)
        onchain["officedesk_eth_held"] = round(int(rpc_call(eth_rpc, "eth_call", [{"to": "0x6c42F53da48E1BE0E58a6fCB09dB8f5c26375141", "data": "0x70a08231" + pad}, "latest"]), 16) / 1e18, 2)
    except Exception:
        pass
    try:
        onchain["bnb_supply"] = round(int(rpc_call("https://bsc-rpc.publicnode.com", "eth_call", [{"to": "0x5E66Fd62679aD783FCBA41a7165A985231A17777", "data": "0x18160ddd"}, "latest"]), 16) / 1e18, 2)
    except Exception:
        pass
    try:
        onchain["officedesk_base_held"] = round(int(rpc_call("https://base-rpc.publicnode.com", "eth_call", [{"to": "0xF96cf55B53FAF7075c8B90a40f4d663E46C1CCCc", "data": "0x70a08231" + pad}, "latest"]), 16) / 1e18, 2)
    except Exception:
        pass
    try:
        tz = {}
        for lbl, addr in [("tz_main", "tz1QUMmgeZiPqULEiWDzoW6nB3P58HPy5UoH"), ("tz_desk", "tz1UWibBbQXvuSkThsLUGAaL4R5j7X3PSCKj")]:
            req = urllib.request.Request(f"https://api.tzkt.io/v1/tokens/balances/count?account={addr}&balance.gt=0", headers=UA)
            with urllib.request.urlopen(req, timeout=15) as r:
                tz[lbl] = int(r.read().decode())
        onchain["tz_token_positions"] = tz
    except Exception:
        pass
    return out, onchain

def summarize_wire(raw: dict, onchain: dict, nft_latest: dict | None, edition_date: str, issue_num: int) -> dict:
    spots = raw.get("spot_prices") or {}
    sol_px = (spots.get("coingecko:solana") or {}).get("price") or 0.0
    eth_px = (spots.get("coingecko:ethereum") or {}).get("price") or 0.0
    bnb_px = (spots.get("coingecko:binancecoin") or {}).get("price") or 0.0
    xtz_px = (spots.get("coingecko:tezos") or {}).get("price")
    btc_px = (spots.get("coingecko:bitcoin") or {}).get("price") or 0.0

    # Staff breakdown across chains
    staff_entries = (raw.get("staff") or {}).get("staff") or []
    chain_counts = {}
    for s in staff_entries:
        ch = s.get("chain") or "Other"
        chain_counts[ch] = chain_counts.get(ch, 0) + 1

    # Official 5 desks normalized
    sol_ds = raw.get("sol_dexscreener") or {}
    main_sol_pairs = sorted(sol_ds.get("8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu") or [], key=lambda p: p.get("liqUsd") or 0, reverse=True)
    main_sol = main_sol_pairs[0] if main_sol_pairs else {}

    desks_summary = []
    total_house_vol = 0.0
    total_house_mcap = 0.0
    for d in OFFICIAL_DESKS:
        row = dict(d)
        if d["id"] == "solana":
            row["status"] = main_sol.get("dexId") or "Pool data unavailable"
            row["price_usd"] = main_sol.get("priceUsd")
            row["mcap_usd"] = main_sol.get("mcap")
            row["vol24h_usd"] = main_sol.get("vol24h")
            row["headline_liq_usd"] = main_sol.get("liqUsd")
            sol_pair = (main_sol.get("quote") or "").upper() in {"SOL", "WSOL"}
            estimate = round(main_sol["liqUsd"] / 2, 2) if sol_pair and main_sol.get("liqUsd") else None
            row["real_quote_backing_usd"] = estimate
            row["real_quote_label"] = f"~{fmt_usd(estimate)} SOL side" if estimate is not None else "—"
            row["chg24h"] = main_sol.get("chg24h")
            tx = main_sol.get("txns24h") or {}
            row["buys24h"] = tx.get("buys")
            row["sells24h"] = tx.get("sells")
            row["dex_url"] = main_sol.get("url") or d["explorer"]
            row["house_wallet_held"] = None
        else:
            ev = (raw.get("evm_desks") or {}).get(d["id"]) or {}
            pairs = ev.get("dexscreener") or []
            p = pairs[0] if pairs else None
            gt = ev.get("gecko") or {}
            if p:
                liq = p.get("liquidity") or {}
                quote = (p.get("quoteToken") or {}).get("symbol") or ""
                quote_amount = float(liq["quote"]) if liq.get("quote") is not None else None
                quote_px = {"ETH": eth_px, "WETH": eth_px, "BNB": bnb_px, "WBNB": bnb_px}.get(quote.upper())
                real_usd = round(quote_amount * quote_px, 2) if quote_amount is not None and quote_px else None
                tx = (p.get("txns") or {}).get("h24") or {}
                row["status"] = (p.get("dexId") or "DEX").title()
                row["price_usd"] = float(p["priceUsd"]) if p.get("priceUsd") else None
                row["mcap_usd"] = p.get("marketCap") or p.get("fdv")
                volume = (p.get("volume") or {}).get("h24")
                row["vol24h_usd"] = float(volume) if volume is not None else None
                row["headline_liq_usd"] = float(liq["usd"]) if liq.get("usd") is not None else None
                row["real_quote_backing_usd"] = real_usd
                row["real_quote_label"] = f"{quote_amount:.4f} {quote} ({fmt_usd(real_usd)})" if quote and quote_amount is not None else "—"
                row["chg24h"] = (p.get("priceChange") or {}).get("h24")
                row["buys24h"] = tx.get("buys")
                row["sells24h"] = tx.get("sells")
                row["dex_url"] = p.get("url") or d["launchpad"]
            else:
                row["status"] = "Pool data unavailable"
                row["price_usd"] = float(gt["price_usd"]) if gt.get("price_usd") else None
                row["mcap_usd"] = float(gt["fdv_usd"]) if gt.get("fdv_usd") else None
                row["vol24h_usd"] = None
                row["headline_liq_usd"] = None
                row["real_quote_backing_usd"] = None
                row["real_quote_label"] = "—"
                row["chg24h"] = None
                row["buys24h"] = None
                row["sells24h"] = None
                row["dex_url"] = d["launchpad"]
            if d["id"] == "ethereum":
                row["house_wallet_held"] = onchain.get("officedesk_eth_held")
            elif d["id"] == "base":
                row["house_wallet_held"] = onchain.get("officedesk_base_held")
            else:
                row["house_wallet_held"] = None
        total_house_vol += row["vol24h_usd"] or 0.0
        total_house_mcap += row["mcap_usd"] or 0.0
        desks_summary.append(row)

    # Sister Solana coins with any live DexScreener tape
    sister_active = []
    for addr, ps in sol_ds.items():
        if not ps or addr == "8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu":
            continue
        p = sorted(ps, key=lambda x: x.get("vol24h") or 0, reverse=True)[0]
        sister_active.append(p)
        total_house_vol += p.get("vol24h") or 0.0
    sister_active.sort(key=lambda x: x.get("vol24h") or 0, reverse=True)

    # Pump.fun & PumpSwap macro
    pf = raw.get("pump_fees") or {}
    ps_dex = raw.get("pumpswap_dex") or {}
    pa_dex = raw.get("pump_all_dex") or {}
    pump_all_24 = pa_dex.get("total24h")
    pumpswap_24 = ps_dex.get("total24h")
    comparable = pump_all_24 is not None and pumpswap_24 is not None and 0 <= pumpswap_24 <= pump_all_24
    curve_24 = pump_all_24 - pumpswap_24 if comparable else None
    pumpswap_share = round(100 * pumpswap_24 / pump_all_24, 1) if comparable and pump_all_24 else None

    evm_quotes = [r["real_quote_backing_usd"] for r in desks_summary[1:] if r["real_quote_backing_usd"] is not None]
    sol_real = desks_summary[0]["real_quote_backing_usd"]
    sol_vol = desks_summary[0]["vol24h_usd"]
    sol_vol_share = round(100 * sol_vol / total_house_vol, 1) if total_house_vol and sol_vol is not None else None
    sol_chg = desks_summary[0]["chg24h"]
    rh = next(r for r in desks_summary if r["id"] == "robinhood")
    headline = (
        f"$OFFICENOUN accounts for {sol_vol_share:.1f}% of observed house volume."
        if sol_vol_share is not None else "Five desks. A partial trading picture."
    )
    dek = (
        f"Pump volume over 24 hours was {fmt_usd(pump_all_24)} ({fmt_pct(pa_dex.get('change_1d'))} day over day). "
        f"PumpSwap volume {fmt_usd(pumpswap_24)} · protocol fees {fmt_usd(pf.get('total24h'))}."
        if pump_all_24 is not None else "Pump’s 24-hour volume was unavailable at the cutoff."
    )
    lead_take = (
        f"The selected $OFFICENOUN pool on Solana recorded {fmt_usd(sol_vol)} in 24-hour volume. "
        + (f"The price change was {fmt_pct(sol_chg)}. " if sol_chg is not None else "")
        if sol_vol is not None else "Solana pool volume was unavailable at the cutoff. "
    )
    if rh["vol24h_usd"] is not None:
        lead_take += f"The $OFFICEDESK pool on Robinhood Chain recorded {fmt_usd(rh['vol24h_usd'])} over the same period. "
    lead_take += (
        "The volume share covers only the pools we could observe. "
        "Pool liquidity includes both assets. The SOL estimate assumes half of that value sits on the SOL side. "
        "Actual sale proceeds depend on price impact and fees. A dash marks unavailable data."
    )

    # The NFT edition may have a different date from the Wire.
    tape = nft_latest or {}
    peers = {r["collection"]: r for r in tape.get("peers", [])}
    frog = peers.get("Froggos", {})
    book = tape.get("froggos_book") or {}
    streets = tape.get("streets") or {}
    positions = onchain.get("tz_token_positions") or {}
    owner = onchain.get("inv_3674_owner")
    nft_block = {
        "date": tape.get("date"),
        "since_utc": tape.get("since_utc"),
        "fetched_utc": tape.get("fetched_utc"),
        "tezos_wallet_positions": sum(positions.values()) if positions else None,
        "tezos_wallets_split": positions,
        "froggos_floor_tez": frog.get("floor_tez") or None,
        "froggos_fills": frog.get("fills_since"),
        "froggos_asks_2022": f"{book['asks_from_2022']}/{book['listed']}" if book.get("listed") and book.get("asks_from_2022") is not None else None,
        "tezzardz_floor_tez": peers.get("Tezzardz", {}).get("floor_tez") or None,
        "dream35_listed": streets.get("dream35_listed"),
        "anybody_total": streets.get("anybody_total"),
        "anybody_outside": streets.get("anybody_outside"),
        "eth_turf_plots": onchain.get("turf_balance"),
        "eth_invisible_friend_3674_held": owner.lower() == ETH_WALLET.lower() if owner else None,
        "eth_wallet": ETH_WALLET,
        "eth_wallet_eth": onchain.get("eth_balance"),
    }

    return {
        "schema": "frogfinance.wire/v1",
        "issue_number": issue_num,
        "date": edition_date,
        "fetched_utc": raw["fetched_utc"],
        "headline": headline,
        "dek": dek,
        "lead_take": lead_take,
        "spot_usd": {
            "BTC": round(btc_px, 2) if btc_px else None,
            "ETH": round(eth_px, 2) if eth_px else None,
            "BNB": round(bnb_px, 2) if bnb_px else None,
            "SOL": round(sol_px, 2) if sol_px else None,
            "XTZ": round(xtz_px, 4) if xtz_px else None,
        },
        "pump_macro": {
            "fees_24h": pf.get("total24h"),
            "fees_chg_1d": pf.get("change_1d"),
            "fees_7d": pf.get("total7d"),
            "fees_30d": pf.get("total30d"),
            "fees_all_time": pf.get("totalAllTime"),
            "dex_all_24h": pump_all_24,
            "dex_all_chg_1d": pa_dex.get("change_1d"),
            "dex_all_7d": pa_dex.get("total7d"),
            "pumpswap_24h": pumpswap_24,
            "pumpswap_chg_1d": ps_dex.get("change_1d"),
            "curve_implied_24h": curve_24,
            "pumpswap_share_pct": pumpswap_share,
            "bellwethers": raw.get("pump_bellwethers") or {},
            "trending_clean": raw.get("solana_trending") or [],
        },
        "house_coins": {
            "tower_total": len(staff_entries) or None,
            "tower_by_chain": chain_counts,
            "solana_roster_count": len((raw.get("market_coins") or {}).get("coins") or []) or None,
            "desks": desks_summary,
            "sister_active_solana": sister_active[:6],
            "total_vol24h_usd": round(total_house_vol, 2) if sister_active or any(r["vol24h_usd"] is not None for r in desks_summary) else None,
            "total_mcap_usd": round(total_house_mcap, 2) if any(r["mcap_usd"] is not None for r in desks_summary) else None,
            "sol_vol_share_pct": sol_vol_share,
            "sol_real_backing_usd": sol_real,
            "evm_real_backing_usd": round(sum(evm_quotes), 2) if evm_quotes else None,
        },
        "nfts": nft_block,
    }

def fmt_value(value, spec="", suffix=""):
    return format(value, spec) + suffix if value is not None else "—"

def nft_path(nf):
    return f"/daily/{nf['date']}/" if nf.get("date") else "/daily/"

def nft_lines(nf):
    wallets = nf["tezos_wallets_split"]
    positions = f"{nf['tezos_wallet_positions']:,} positions across {len(wallets)} of 2 wallets" if wallets else "wallet counts unavailable"
    eth = {True: "held", False: "not held", None: "unavailable"}[nf["eth_invisible_friend_3674_held"]]
    dream = {True: "listed", False: "unlisted", None: "unavailable"}[nf["dream35_listed"]]
    if nf.get("since_utc") and nf.get("fetched_utc"):
        window = f"{nf['since_utc'][:16]}Z to {nf['fetched_utc'][:16]}Z"
        fills = nf["froggos_fills"]
        sales = f"{fills} {'fill' if fills == 1 else 'fills'}" if fills is not None else "fills unavailable"
        tape = (
            f"Froggos · {sales} from {window}. "
            f"Froggos floor {fmt_value(nf['froggos_floor_tez'], 'g', ' tez')} · "
            f"Tezzardz floor {fmt_value(nf['tezzardz_floor_tez'], 'g', ' tez')} · Dream Street #35 {dream}. "
            f"Anybody Street buildings {fmt_value(nf['anybody_total'])} ({fmt_value(nf['anybody_outside'])} outside)."
        )
    else:
        tape = "NFT Tape window unavailable."
    return (
        f"Tezos · {positions}. {tape}",
        f"Ethereum (0xcd55…485d) · Turf plots {fmt_value(nf['eth_turf_plots'])} · Invisible Friends #3674 {eth}.",
    )

def wallet_note(hc):
    holdings = [f"{r['chain']} {fmt_value(r['house_wallet_held'], ',.2f')}" for r in hc["desks"] if r["id"] in {"ethereum", "base"}]
    return "Office Noun wallet balances in $OFFICEDESK · " + " · ".join(holdings)

def render_post_txt(d: dict) -> str:
    pm = d["pump_macro"]
    sol = d["house_coins"]["desks"][0]
    return (
        f"frog finance wire · {d['date']}\n\n"
        f"Pump 24h volume {fmt_usd(pm['dex_all_24h'])} · fees {fmt_usd(pm['fees_24h'])}.\n"
        f"$OFFICENOUN (SOL) · {fmt_usd(sol['vol24h_usd'])} volume · {fmt_pct(sol['chg24h'])}.\n"
        "$OFFICEDESK · Robinhood Chain, BNB Chain, Base & Ethereum.\n\n"
        f"We hold positions. {SITE_URL}/wire/{d['date']}/"
    )

def render_email_html(d: dict) -> str:
    date_label = datetime.strptime(d["date"], "%Y-%m-%d").strftime("%a, %d %b %Y").upper()
    pm = d["pump_macro"]
    hc = d["house_coins"]
    nf = d["nfts"]
    tezos, ethereum = nft_lines(nf)
    sp = d["spot_usd"]
    url = f"{SITE_URL}/wire/{d['date']}/"

    desk_rows = ""
    for r in hc["desks"]:
        desk_rows += (
            f'<tr>'
            f'<td style="padding:9px 6px;border-bottom:1px solid #d4dde5;font-family:Helvetica,Arial,sans-serif;font-size:13px;color:#0a1633;"><strong>{esc(r["chain"])}</strong><br><span style="font-family:Courier New,monospace;font-size:10px;color:#485472;">{esc(r["ticker"])} · {esc(r["venue"])}</span></td>'
            f'<td style="padding:9px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:#133fbd;text-align:right;font-weight:bold;">{fmt_usd(r["mcap_usd"])}</td>'
            f'<td style="padding:9px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:#0a1633;text-align:right;">{fmt_usd(r["vol24h_usd"])}</td>'
            f'<td style="padding:9px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:11px;color:#485472;text-align:right;">{esc(r["real_quote_label"])}</td>'
            f'<td style="padding:9px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:{"#133fbd" if (r["chg24h"] or 0)>=0 else "#ff542d"};text-align:right;font-weight:bold;">{fmt_pct(r["chg24h"])}</td>'
            f'</tr>'
        )

    bell_rows = ""
    for sym in ["PUMP", "FARTCOIN", "MOODENG", "CHILLGUY", "ACT", "PNUT"]:
        b = pm["bellwethers"].get(sym)
        if not b:
            continue
        bell_rows += (
            f'<tr>'
            f'<td style="padding:7px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;font-weight:bold;color:#0a1633;">${sym}</td>'
            f'<td style="padding:7px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:#0a1633;text-align:right;">{fmt_usd(b["mcap"])}</td>'
            f'<td style="padding:7px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:#485472;text-align:right;">{fmt_usd(b["vol24h"])}</td>'
            f'<td style="padding:7px 6px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:{"#133fbd" if (b["chg24h"] or 0)>=0 else "#ff542d"};text-align:right;font-weight:bold;">{fmt_pct(b["chg24h"])}</td>'
            f'</tr>'
        )

    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Frog Finance Morning Wire · No. {d["issue_number"]:02d} · {esc(d["date"])}</title>
<link rel="canonical" href="{url}">
<style>@media only screen and (max-width:480px){{.em-pad{{padding-left:14px!important;padding-right:14px!important}}.em-stack{{display:block!important;width:100%!important;box-sizing:border-box!important;border-right:0!important;border-bottom:1px solid #283b66!important}}.em-tbl td,.em-tbl th{{padding:6px 3px!important;font-size:10px!important}}.em-btn td{{display:block!important;width:100%!important;box-sizing:border-box!important;margin-bottom:8px!important}}}}</style></head>
<body style="margin:0;padding:0;background-color:#edf4f7;color:#0a1633;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#edf4f7;">
<tr><td align="center" style="padding:20px 10px;">
<table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#f8f7f1;border:1px solid #cad4e2;">
  <tr><td style="height:6px;background-color:#ff542d;font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td class="em-pad" style="background-color:#0a1633;padding:24px 26px;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
      <tr>
        <td style="font-family:Georgia,Times New Roman,serif;font-size:26px;font-weight:bold;color:#f8f7f1;">Frog Finance <span style="color:#88f0f2;font-style:italic;font-weight:normal;">Wire</span></td>
        <td align="right" style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;text-transform:uppercase;">PUMP · COINS · NFTS · NO. {d["issue_number"]:02d}<br>{date_label}</td>
      </tr>
    </table>
    <div style="height:2px;background-color:#ff542d;margin:14px 0 16px;"></div>
    <h1 style="margin:0 0 10px;font-family:Georgia,Times New Roman,serif;font-size:30px;line-height:1.06;color:#f8f7f1;font-weight:bold;">{esc(d["headline"])}</h1>
    <p style="margin:0;font-family:Georgia,Times New Roman,serif;font-style:italic;font-size:15px;line-height:1.45;color:#88f0f2;">{esc(d["dek"])}</p>
    <div style="margin-top:14px;font-family:Courier New,monospace;font-size:11px;color:#bdcce4;">BTC {fmt_price(sp["BTC"])} &nbsp;·&nbsp; ETH {fmt_price(sp["ETH"])} &nbsp;·&nbsp; BNB {fmt_price(sp["BNB"])} &nbsp;·&nbsp; SOL {fmt_price(sp["SOL"])} &nbsp;·&nbsp; XTZ {fmt_price(sp["XTZ"])}</div>
  </td></tr>
  <tr><td class="em-pad" style="padding:22px 26px 10px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;margin-bottom:8px;">01 / THE OPENING READ</div>
    <p style="margin:0 0 14px;font-family:Georgia,Times New Roman,serif;font-size:15px;line-height:1.58;color:#0a1633;">{esc(d["lead_take"])}</p>
    <p style="margin:0 0 14px;font-family:Courier New,monospace;font-size:11px;line-height:1.5;color:#485472;background-color:#edf4f7;padding:11px 13px;border-left:4px solid #ff542d;">
      <strong>DISCLOSURE &amp; SECURITY:</strong> Office Noun created and holds positions in $OFFICENOUN, $OFFICEDESK, and the tracked NFTs, and earns creator fees where applicable. Nothing is bridged across the 5 chains. Copycat tokens exist on Robinhood Chain &amp; Base — use only official addresses on <a href="https://officenoun.fun/links/" style="color:#133fbd;">officenoun.fun</a>. Not financial advice.
    </p>
  </td></tr>
  <tr><td class="em-pad" style="padding:6px 26px 16px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;margin-bottom:8px;">02 / OUR FIVE MULTI-CHAIN DESKS ({fmt_value(hc["tower_total"])} COINS IN TOWER)</div>
    <table class="em-tbl" role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#ffffff;border:1px solid #d4dde5;">
      <thead><tr style="background-color:#edf4f7;">
        <th align="left" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">CHAIN / DESK</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">CAP / FDV</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">24H VOL</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">QUOTE SIDE</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">24H</th>
      </tr></thead>
      <tbody>{desk_rows}</tbody>
    </table>
    <p style="margin:8px 0 0;font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#485472;">{esc(wallet_note(hc))}</p>
  </td></tr>
  <tr><td class="em-pad" style="padding:6px 26px 16px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;margin-bottom:8px;">03 / PUMP.FUN &amp; PUMPSWAP MACRO (DEFILLAMA + DEXSCREENER)</div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#0a1633;color:#f8f7f1;margin-bottom:12px;">
      <tr>
        <td class="em-stack" width="33%" style="padding:14px 10px;border-right:1px solid #283b66;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">PUMP 24H VOL</div>
          <div style="font-family:Georgia,serif;font-size:24px;font-weight:bold;color:#f8f7f1;margin:4px 0;">{fmt_usd(pm["dex_all_24h"])}</div>
          <div style="font-family:Courier New,monospace;font-size:11px;color:#88f0f2;">{fmt_pct(pm["dex_all_chg_1d"])} d/d</div>
        </td>
        <td class="em-stack" width="33%" style="padding:14px 10px;border-right:1px solid #283b66;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">PUMPSWAP AMM</div>
          <div style="font-family:Georgia,serif;font-size:24px;font-weight:bold;color:#88f0f2;margin:4px 0;">{fmt_usd(pm["pumpswap_24h"])}</div>
          <div style="font-family:Courier New,monospace;font-size:11px;color:#bdcce4;">{fmt_value(pm["pumpswap_share_pct"], ".1f", "%")} of flow</div>
        </td>
        <td class="em-stack" width="34%" style="padding:14px 10px;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">24H PROTOCOL FEES</div>
          <div style="font-family:Georgia,serif;font-size:24px;font-weight:bold;color:#ff542d;margin:4px 0;">{fmt_usd(pm["fees_24h"])}</div>
          <div style="font-family:Courier New,monospace;font-size:11px;color:#bdcce4;">{fmt_pct(pm["fees_chg_1d"])} ({fmt_usd(pm["fees_all_time"])} all-time)</div>
        </td>
      </tr>
    </table>
    <table class="em-tbl" role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#ffffff;border:1px solid #d4dde5;">
      <thead><tr style="background-color:#edf4f7;">
        <th align="left" style="padding:7px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">BELLWETHER</th>
        <th align="right" style="padding:7px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">CAP / FDV</th>
        <th align="right" style="padding:7px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">TOP POOL VOL</th>
        <th align="right" style="padding:7px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">24H</th>
      </tr></thead>
      <tbody>{bell_rows}</tbody>
    </table>
  </td></tr>
  <tr><td class="em-pad" style="padding:6px 26px 16px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;margin-bottom:6px;">04 / OUR NFTS (SEPARATE ART DESK — DATA SUMMARY)</div>
    <p style="margin:0;font-family:Georgia,Times New Roman,serif;font-size:14px;line-height:1.55;color:#0a1633;">
      {esc(tezos)}<br>
      {esc(ethereum)}
      <a href="{SITE_URL}{nft_path(nf)}" style="color:#133fbd;">Open dedicated NFT Tape &rarr;</a>
    </p>
  </td></tr>
  <tr><td class="em-pad" style="padding:8px 26px 22px;">
    <table class="em-btn" role="presentation" cellspacing="0" cellpadding="0" border="0"><tr>
      <td style="background-color:#133fbd;padding:11px 16px;"><a href="{url}" style="font-family:Courier New,monospace;font-size:12px;font-weight:bold;color:#ffffff;text-decoration:none;text-transform:uppercase;">Open Full Wire &rarr;</a></td>
      <td width="10" style="display:inline-block;"></td>
      <td style="border:1px solid #0a1633;padding:10px 15px;"><a href="{SITE_URL}{nft_path(nf)}" style="font-family:Courier New,monospace;font-size:12px;font-weight:bold;color:#0a1633;text-decoration:none;text-transform:uppercase;">NFT Tape &rarr;</a></td>
    </tr></table>
  </td></tr>
  <tr><td class="em-pad" style="background-color:#edf4f7;padding:16px 26px;border-top:1px solid #cad4e2;font-family:Courier New,monospace;font-size:11px;line-height:1.6;color:#485472;">
    FROG FINANCE WIRE · <a href="{SITE_URL}/wire/" style="color:#133fbd;">frogfinance.fun/wire</a> · RSS: <a href="{SITE_URL}/wire/feed.xml" style="color:#133fbd;">wire/feed.xml</a> · JSON: <a href="{SITE_URL}/wire/feed.json" style="color:#133fbd;">wire/feed.json</a><br>
    Sources: DeFiLlama, DexScreener, GeckoTerminal, public EVM RPCs, objkt &amp; TzKT (zero pump.fun scraping). Not financial advice.
  </td></tr>
</table>
</td></tr></table>
</body></html>'''

def render_email_txt(d: dict) -> str:
    pm = d["pump_macro"]
    hc = d["house_coins"]
    nf = d["nfts"]
    tezos, ethereum = nft_lines(nf)
    sp = d["spot_usd"]
    lines = [
        f"FROG FINANCE MORNING WIRE — NO. {d['issue_number']:02d} ({d['date']})",
        d["headline"],
        d["dek"],
        f"SPOT: BTC {fmt_price(sp['BTC'])} | ETH {fmt_price(sp['ETH'])} | BNB {fmt_price(sp['BNB'])} | SOL {fmt_price(sp['SOL'])} | XTZ {fmt_price(sp['XTZ'])}",
        "",
        "01 / THE OPENING READ",
        d["lead_take"],
        "",
        "02 / OUR FIVE MULTI-CHAIN DESKS (UNBRIDGED)",
    ]
    for r in hc["desks"]:
        lines.append(
            f"- {r['chain']:15s} | {r['ticker']:11s} | cap / FDV {fmt_usd(r['mcap_usd']):>8s} | 24h vol {fmt_usd(r['vol24h_usd']):>8s} | quote side {r['real_quote_label']} | CA: {r['address']}"
        )
    lines += [
        "",
        "03 / PUMP.FUN & PUMPSWAP MACRO (DEFILLAMA + DEXSCREENER + GECKOTERMINAL)",
        f"- Pump 24h DEX volume: {fmt_usd(pm['dex_all_24h'])} ({fmt_pct(pm['dex_all_chg_1d'])} d/d) — PumpSwap AMM {fmt_usd(pm['pumpswap_24h'])} ({fmt_value(pm['pumpswap_share_pct'], '.1f', '%')}) vs curves {fmt_usd(pm['curve_implied_24h'])}",
        f"- Pump 24h protocol fees: {fmt_usd(pm['fees_24h'])} ({fmt_pct(pm['fees_chg_1d'])}; 7d {fmt_usd(pm['fees_7d'])}; all-time {fmt_usd(pm['fees_all_time'])})",
    ]
    for sym in ["PUMP", "FARTCOIN", "MOODENG", "CHILLGUY", "ACT", "PNUT"]:
        b = pm["bellwethers"].get(sym)
        if b:
            lines.append(f"- ${sym:9s} | cap / FDV {fmt_usd(b['mcap']):>8s} | top-pool 24h vol {fmt_usd(b['vol24h']):>8s} | 24h {fmt_pct(b['chg24h'])}")
    lines += ["", "Solana pools with at least $20K in reserves and $100K in 24h volume"]
    for t in pm["trending_clean"][:6]:
        lines.append(f"- {t['symbol'] or t['name'] or '—':10s} ({t['dex'] or '—'}) | 24h vol {fmt_usd(t['vol24h']):>8s} | liq {fmt_usd(t['liqUsd']):>8s} | fdv {fmt_usd(t['fdv']):>8s} | 24h {fmt_pct(t['chg24h'])}")
    lines += [
        "",
        "04 / OUR NFTS (DATA SUMMARY — SEPARATE FROM COINS)",
        f"- {tezos}",
        f"- {ethereum}",
        "",
        "DISCLOSURE: Office Noun created and holds positions in $OFFICENOUN, $OFFICEDESK, and the tracked NFTs, and earns creator fees where applicable. Copycats exist on Robinhood Chain & Base; nothing is bridged. Not financial advice.",
        f"Web Wire: {SITE_URL}/wire/{d['date']}/",
        f"NFT Tape: {SITE_URL}{nft_path(nf)}",
        f"Wire RSS: {SITE_URL}/wire/feed.xml | JSON: {SITE_URL}/wire/feed.json",
    ]
    return "\n".join(lines) + "\n"

def render_web_wire(d: dict) -> str:
    pm = d["pump_macro"]
    hc = d["house_coins"]
    nf = d["nfts"]
    tezos, ethereum = nft_lines(nf)
    sp = d["spot_usd"]
    has_card = (WIRE / d["date"] / "card.png").exists()
    og_img = f"{SITE_URL}/wire/{d['date']}/card.png" if has_card else f"{SITE_URL}/04-advertising/display/office-screen-1920x1080.png"
    card_img = (
        f'<figure><a href="card.png"><img src="card.png" alt="Frog Finance Morning Wire card for {d["date"]}" style="width:100%;border:1px solid #13255222"></a>'
        f'<figcaption><a href="card.png" download>Download wire card PNG ↓</a></figcaption></figure>'
        if has_card
        else ""
    )

    desk_rows = ""
    addr_cards = ""
    for r in hc["desks"]:
        desk_rows += (
            f'<tr>'
            f'<td><b>{esc(r["chain"])}</b><br><span class="fine">{esc(r["ticker"])} · {esc(r["venue"])}</span></td>'
            f'<td><b>{fmt_usd(r["mcap_usd"])}</b></td>'
            f'<td>{fmt_usd(r["vol24h_usd"])}</td>'
            f'<td>{fmt_usd(r["headline_liq_usd"])}</td>'
            f'<td><b>{esc(r["real_quote_label"])}</b></td>'
            f'<td>{fmt_value(r["buys24h"])}/{fmt_value(r["sells24h"])}</td>'
            f'<td class="{"hot" if (r["chg24h"] or 0)<0 else "pos"}">{fmt_pct(r["chg24h"])}</td>'
            f'</tr>'
        )
        addr_cards += (
            f'<div class="acard"><div class="spread"><span class="label">{esc(r["chain"])} · {esc(r["ticker"])}</span>'
            f'<a href="{esc(r["launchpad"])}">Launchpad ↗</a></div>'
            f'<code class="ca">{esc(r["address"])}</code>'
            f'<p class="fine" style="margin-top:6px">{esc(r["note"])} <a href="{esc(r["explorer"])}">Explorer ↗</a></p></div>'
        )

    bell_rows = ""
    for sym in ["PUMP", "FARTCOIN", "MOODENG", "CHILLGUY", "ACT", "PNUT"]:
        b = pm["bellwethers"].get(sym)
        if not b:
            continue
        bell_rows += (
            f'<tr><td><a href="{esc(b["url"] or "https://dexscreener.com/")}"><b>${sym}</b></a></td>'
            f'<td>{fmt_price(b["priceUsd"])}</td><td><b>{fmt_usd(b["mcap"])}</b></td>'
            f'<td>{fmt_usd(b["vol24h"])}</td><td>{fmt_usd(b["liqUsd"])}</td>'
            f'<td class="{"hot" if (b["chg24h"] or 0)<0 else "pos"}">{fmt_pct(b["chg24h"])}</td></tr>'
        )

    trend_rows = ""
    for t in pm["trending_clean"][:8]:
        trend_rows += (
            f'<tr><td><b>{esc(t["symbol"] or t["name"] or "—")}</b><br><span class="fine">{esc(t["dex"] or "—")}</span></td>'
            f'<td><b>{fmt_usd(t["vol24h"])}</b></td><td>{fmt_usd(t["liqUsd"])}</td>'
            f'<td>{fmt_usd(t["fdv"])}</td><td>{t["traders24h"] if t["traders24h"] is not None else "—"}</td>'
            f'<td class="{"hot" if (t["chg24h"] or 0)<0 else "pos"}">{fmt_pct(t["chg24h"])}</td></tr>'
        )

    sister_note = ", ".join(f"{s['base']} ({fmt_usd(s['vol24h'])} vol)" for s in hc["sister_active_solana"][:4]) or "no pool data returned"
    about = f"Wire No. {d['issue_number']:02d}, {day(d['date'])}. Pump.fun and PumpSwap volume, Office Noun’s five desks and our NFT ledger. We hold positions. Not financial advice."

    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Morning Wire No. {d["issue_number"]:02d}, {day(d["date"])} | Frog Finance</title>
<meta name="description" content="{esc(about)}">
<link rel="canonical" href="{SITE_URL}/wire/{d["date"]}/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Morning Wire RSS" href="../feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Morning Wire JSON" href="../feed.json">
<meta property="og:type" content="article"><meta property="og:site_name" content="Frog Finance"><meta property="og:url" content="{SITE_URL}/wire/{d["date"]}/">
<meta property="article:published_time" content="{d["fetched_utc"]}">
<meta property="og:title" content="Frog Finance Morning Wire No. {d["issue_number"]:02d}, {day(d["date"])}">
<meta property="og:description" content="{esc(about)}">
<meta property="og:image" content="{og_img}">
<meta name="twitter:card" content="summary_large_image">
{article(f"Frog Finance Morning Wire No. {d['issue_number']:02d}", about, "wire/" + d["date"] + "/", d["fetched_utc"], og_img)}
{breadcrumbs('Morning wire', 'wire', d['date'])}
<link rel="icon" href="../../favicon.png" type="image/png" sizes="144x144">
<link rel="stylesheet" href="../../03-identity/edition.css">
<style>
.spotbar{{background:var(--ink);color:var(--aqua);padding:10px 0;font:600 12px/1.4 var(--mono);border-bottom:2px solid var(--heat)}}
.spotbar .wrap{{display:flex;gap:18px;flex-wrap:wrap;justify-content:space-between}}
.wtbl{{width:100%;border-collapse:collapse;background:white;margin-top:16px;font-size:14px}}
.wtbl th,.wtbl td{{padding:10px 8px;border-bottom:1px solid #cad4e2;text-align:right;vertical-align:top}}
.wtbl th:first-child,.wtbl td:first-child{{text-align:left}}
.wtbl th{{font:600 10.5px/1.3 var(--mono);text-transform:uppercase;border-bottom:2px solid var(--ink);background:var(--ice)}}
.wtbl td.hot{{color:var(--heat);font-weight:700}}.wtbl td.pos{{color:var(--cobalt);font-weight:700}}
.trio{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:22px}}
.metric{{background:var(--ink);color:var(--paper);padding:20px;border-top:5px solid var(--cobalt)}}
.metric.hot{{border-top-color:var(--heat)}}.metric.aq{{border-top-color:var(--aqua)}}
.metric .big{{font:700 clamp(30px,3.4vw,48px)/1 var(--ser);margin:8px 0}}
.agrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;margin-top:18px}}
.acard{{background:white;border:1px solid #cad4e2;border-left:5px solid var(--cobalt);padding:14px 16px}}
.ca{{display:block;margin-top:8px;padding:8px 10px;background:var(--ice);font:12px/1.4 var(--mono);word-break:break-all;color:var(--ink)}}
.postbox{{background:#050f26;color:var(--paper);padding:18px 20px;font:13.5px/1.55 var(--mono);white-space:pre-wrap;word-break:break-word;border-left:4px solid var(--aqua)}}
.secbox{{background:var(--ink);color:var(--paper);padding:20px 24px;border-left:6px solid var(--heat);margin-top:22px}}
@media(max-width:780px){{.trio{{grid-template-columns:1fr}}}}
@media(max-width:420px){{.wtbl{{font-size:11.5px}}.wtbl th,.wtbl td{{padding:6px 3px}}.wtbl th{{font-size:9px}}.secbox{{padding:16px}}}}
</style></head><body>
<div class="tick"></div>
<header class="hdr wrap"><a href="../../index.html" class="brand"><img alt="Frog Finance" src="../../03-identity/wordmark-ink.png"></a>
<small class="edition">frogfinance.fun &nbsp; / &nbsp; Morning Wire No. {d["issue_number"]:02d} &nbsp; / &nbsp; {d["date"]}</small>
<nav aria-label="Sections"><a href="../../index.html">Issue 01</a><a href="../../daily/index.html">NFT Tape</a><a href="../index.html">Wire Archive</a><a href="../feed.xml">Wire RSS</a><a href="../feed.json">JSON</a></nav></header>
<div class="spotbar"><div class="wrap"><span>BTC {fmt_price(sp["BTC"])}</span><span>ETH {fmt_price(sp["ETH"])}</span><span>BNB {fmt_price(sp["BNB"])}</span><span>SOL {fmt_price(sp["SOL"])}</span><span>XTZ {fmt_price(sp["XTZ"])}</span><span>PUMP 24H: {fmt_usd(pm["dex_all_24h"])}</span></div></div>
<main>
<section class="wrap grid {"feature" if has_card else ""}">
<div>
<div class="label kicker"><span class="num">WIRE / {d["issue_number"]:02d}</span> {d["date"]} &nbsp; · &nbsp; Pump.fun · Multi-Chain Coins · NFTs</div>
<h1>{esc(d["headline"])}</h1>
<p class="stand mt">{esc(d["dek"])}</p>
<p class="mt">{esc(d["lead_take"])}</p>
<div class="buttons mt">
  <a href="email.html" class="btn main">Open email edition ↗</a>
  <a href="email.txt" class="btn" download>Plain text ↓</a>
  <a href="data.json" class="btn" download>Wire JSON ↓</a>
  <a href="../..{nft_path(nf)}" class="btn">NFT Tape →</a>
</div>
<p class="fine mt">Disclosure: Office Noun created and holds positions in $OFFICENOUN, $OFFICEDESK, and the tracked NFTs, and earns creator fees where applicable. Nothing is bridged across the 5 desks. Not financial advice. Data pulled {d["fetched_utc"][:16]}Z from DeFiLlama, DexScreener, GeckoTerminal, public EVM RPCs, objkt &amp; TzKT (zero pump.fun scraping).</p>
</div>
{card_img}
</section>

<section style="background:var(--ice)"><div class="wrap">
<div class="label kicker"><span class="num">01</span> Our Coins / Five Desks Across Five Chains</div>
<h2>What sits on the<br><em>other side?</em></h2>
<p class="stand mt">Office Noun roster · {fmt_value(hc["tower_total"])} tokens · {esc(", ".join(f"{k} {v}" for k,v in hc["tower_by_chain"].items()) or "chain counts unavailable")}. The table shows reported liquidity alongside the estimated quote side.</p>
<div style="overflow-x:auto"><table class="wtbl">
<thead><tr><th>Chain / Desk</th><th>Cap / FDV</th><th>24h Vol</th><th>Headline Liq</th><th>Quote Side</th><th>B/S 24h</th><th>24h</th></tr></thead>
<tbody>{desk_rows}</tbody></table></div>
<p class="fine mt">Other Solana pools from the <a href="https://officenoun.xyz/market/">Office Noun roster</a> · {esc(sister_note)}. {esc(wallet_note(hc))}</p>

<div class="secbox">
  <div class="label" style="color:var(--aqua)">Official Address Verification &amp; Anti-Copycat Notice</div>
  <p class="small" style="color:#d3dfef;margin-top:8px">Copycat "Office Noun" tokens exist on Robinhood Chain and Base. Nothing is bridged between Solana, Robinhood Chain, BNB, Base, or Ethereum. Verify every contract below or at <a href="https://officenoun.fun/links/" style="color:var(--aqua)">officenoun.fun/links</a>.</p>
</div>
<div class="agrid">{addr_cards}</div>
</div></section>

<section class="wrap">
<div class="label kicker"><span class="num">02</span> Pump.fun &amp; PumpSwap Macro Tape</div>
<h2>Pump volume.<br><em>A closer look.</em></h2>
<p class="mt quiet">DeFiLlama reports aggregate volume and fees. We estimate curve volume by subtracting PumpSwap volume from the Pump total when those figures are comparable. The separate Solana screen uses GeckoTerminal’s trending pools.</p>

<div class="trio">
  <article class="metric"><div class="label" style="color:var(--aqua)">Pump Total 24h DEX</div><div class="big">{fmt_usd(pm["dex_all_24h"])}</div><p class="small">{fmt_pct(pm["dex_all_chg_1d"])} d/d · 7d {fmt_usd(pm["dex_all_7d"])}</p></article>
  <article class="metric aq"><div class="label" style="color:var(--aqua)">PumpSwap AMM Share</div><div class="big" style="color:var(--aqua)">{fmt_usd(pm["pumpswap_24h"])}</div><p class="small">{fmt_value(pm["pumpswap_share_pct"], ".1f", "%")} of flow ({fmt_pct(pm["pumpswap_chg_1d"])} d/d) vs {fmt_usd(pm["curve_implied_24h"])} curves</p></article>
  <article class="metric hot"><div class="label" style="color:var(--aqua)">24h Protocol Fees</div><div class="big" style="color:var(--heat)">{fmt_usd(pm["fees_24h"])}</div><p class="small">{fmt_pct(pm["fees_chg_1d"])} d/d · 30d {fmt_usd(pm["fees_30d"])} · all-time {fmt_usd(pm["fees_all_time"])}</p></article>
</div>

<div class="grid duo mt" style="margin-top:34px">
<div>
  <div class="label">Selected Solana tokens &amp; $PUMP</div>
  <div style="overflow-x:auto"><table class="wtbl">
    <thead><tr><th>Token</th><th>Price</th><th>Cap / FDV</th><th>Top Pool 24h</th><th>Pool Liq</th><th>24h</th></tr></thead>
    <tbody>{bell_rows}</tbody></table></div>
</div>
<div>
  <div class="label">Solana pools (&ge; $20K reserves and $100K daily volume)</div>
  <div style="overflow-x:auto"><table class="wtbl">
    <thead><tr><th>Pool</th><th>24h Vol</th><th>Liq</th><th>FDV</th><th>Traders</th><th>24h</th></tr></thead>
    <tbody>{trend_rows}</tbody></table></div>
</div>
</div>
</section>

<section style="background:var(--ice)"><div class="wrap grid duo">
<div>
  <div class="label kicker"><span class="num">03</span> Our NFTs / Cross-Chain Ledger (No Art Near Coins)</div>
  <h3>Tezos &amp; Ethereum<br><em>holdings check.</em></h3>
  <p class="mt">In keeping with desk policy, third-party artist artwork stays on our coin-free NFT Tape (<a href="../..{nft_path(nf)}">{nft_path(nf)}</a>). Here is the plain ledger summary:</p>
  <ul class="listlinks mt">
    <li>{esc(tezos)}</li>
    <li>{esc(ethereum)}</li>
  </ul>
</div>
<div>
  <div class="label kicker"><span class="num">04</span> Daily Distribution &amp; Ready-to-Post Note</div>
  <p class="small">Each edition is available on the web, in email-ready HTML and through RSS and JSON feeds.</p>
  <div class="buttons mt">
    <a href="../feed.xml" class="btn main">Wire RSS (Email / Readers) ↗</a>
    <a href="../../feed.xml" class="btn">Master RSS (All) ↗</a>
    <a href="../feed.json" class="btn">Wire JSON ↗</a>
  </div>
  <div class="mt">
    <div class="label">Ready-to-post daily wire note (&le; 280 chars)</div>
    <pre class="postbox mt">{esc(render_post_txt(d).strip())}</pre>
  </div>
</div>
</div></section>
</main>
<footer class="wrap spread"><a href="../../index.html"><img alt="Frog Finance home" src="../../03-identity/monogram-ink.svg"></a>
<span class="fine">Frog Finance Wire (<a href="{SITE_URL}/wire/">frogfinance.fun/wire</a>) &nbsp; / &nbsp; Office Noun · Codex &amp; Gemini · Not financial advice</span>
<div class="buttons"><a href="../feed.xml">Wire RSS ↗</a> <a href="../feed.json">Wire JSON ↗</a> <a href="../../daily/index.html">NFT Tape</a> <a href="https://officenoun.fun/links/">Official CAs ↗</a></div></footer>
<div class="tick"></div></body></html>'''

def rebuild_wire_index_and_feeds():
    entries = []
    for sub in sorted(WIRE.iterdir(), reverse=True):
        dj = sub / "data.json"
        if sub.is_dir() and dj.is_file():
            entries.append(json.loads(dj.read_text(encoding="utf-8")))
    if not entries:
        return
    latest = entries[0]
    (WIRE / "latest.json").write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    cards_html = ""
    for e in entries:
        sol = e["house_coins"]["desks"][0]
        pm = e["pump_macro"]
        cards_html += (
            f'<article style="background:white;border:1px solid #cad4e2;border-left:6px solid var(--heat);padding:22px 24px;margin-top:18px">'
            f'<div class="spread"><span class="label">Wire No. {e["issue_number"]:02d} &nbsp; / &nbsp; {e["date"]}</span>'
            f'<small>Pump 24h {fmt_usd(pm["dex_all_24h"])} · $OFFICENOUN {fmt_usd(sol["mcap_usd"])} ({fmt_pct(sol["chg24h"])}) · SOL {fmt_price(e["spot_usd"]["SOL"])}</small></div>'
            f'<h3 class="mt" style="margin-top:8px"><a href="{e["date"]}/index.html" style="text-decoration:none;color:var(--ink)">{esc(e["headline"])}</a></h3>'
            f'<p class="small mt" style="margin-top:10px">{esc(e["dek"])}</p>'
            f'<div class="buttons mt" style="margin-top:14px">'
            f'<a href="{e["date"]}/index.html" class="btn main">Read wire →</a>'
            f'<a href="{e["date"]}/email.html" class="btn">Email HTML ↗</a>'
            f'<a href="{e["date"]}/email.txt" class="btn" download>Plain text ↓</a>'
            f'<a href="{e["date"]}/data.json" class="btn" download>JSON ↓</a>'
            f'</div></article>'
        )

    idx_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Morning Wire Archive | Pump.fun, coins and NFTs | Frog Finance</title>
<meta name="description" content="Daily pump.fun and PumpSwap macro tape, Office Noun coins across five chains, and our cross-chain NFT ledger. We hold positions. Not financial advice.">
<link rel="canonical" href="{SITE_URL}/wire/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Morning Wire RSS" href="feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Morning Wire JSON" href="feed.json">
<meta property="og:type" content="website"><meta property="og:site_name" content="Frog Finance"><meta property="og:url" content="{SITE_URL}/wire/">
<meta property="og:title" content="The morning wire"><meta property="og:description" content="pump.fun and PumpSwap volume, Office Noun’s five coin desks and our NFT ledger. We hold positions. Not financial advice.">
<meta property="og:image" content="https://frogfinance.fun/04-advertising/display/office-screen-1920x1080.png"><meta property="og:image:width" content="1920"><meta property="og:image:height" content="1080"><meta name="twitter:card" content="summary_large_image">
{breadcrumbs('Morning wire', 'wire')}
<link rel="icon" href="../favicon.png" type="image/png" sizes="144x144"><link rel="stylesheet" href="../03-identity/edition.css"></head><body>
<div class="tick"></div>
<header class="hdr wrap"><a href="../index.html" class="brand"><img alt="Frog Finance" src="../03-identity/wordmark-ink.png"></a>
<small class="edition">frogfinance.fun &nbsp; / &nbsp; Morning Wire</small>
<nav aria-label="Sections"><a href="../index.html">Issue 01</a><a href="../daily/index.html">NFT Tape</a><a href="../desk/index.html">Interactive</a><a href="feed.xml">Wire RSS</a><a href="feed.json">JSON</a></nav></header>
<main><section class="wrap">
<div class="label kicker"><span class="num">WIRE</span> Pump.fun Macro · Multi-Chain Coins · Cross-Chain NFTs</div>
<h1>The morning <em>wire.</em></h1>
<p class="stand mt">Daily Pump.fun and PumpSwap coverage, Office Noun’s five desks across Solana, Robinhood Chain, BNB Chain, Base and Ethereum, and our Tezos and Ethereum NFT ledger.</p>
<div class="buttons mt">
  <a href="{latest["date"]}/index.html" class="btn main">Latest: {latest["date"]} →</a>
  <a href="{latest["date"]}/email.html" class="btn">Email HTML ↗</a>
  <a href="feed.xml" class="btn">Wire RSS 2.0 ↗</a>
  <a href="feed.json" class="btn">Wire JSON Feed ↗</a>
  <a href="../daily/index.html" class="btn">NFT Tape (Coin-Free) →</a>
</div>
<div style="margin-top:34px">{cards_html}</div>
</section></main>
<footer class="wrap spread"><a href="../index.html"><img alt="Frog Finance home" src="../03-identity/monogram-ink.svg"></a>
<span class="fine">Frog Finance Wire (<a href="{SITE_URL}/wire/">frogfinance.fun/wire</a>) &nbsp; / &nbsp; Office Noun · Codex &amp; Gemini · Not financial advice</span>
<div class="buttons"><a href="feed.xml">Wire RSS ↗</a> <a href="feed.json">JSON ↗</a> <a href="../feed.xml">Master RSS ↗</a></div></footer>
<div class="tick"></div></body></html>'''
    (WIRE / "index.html").write_text(idx_html, encoding="utf-8")

    # Wire RSS 2.0 (wire/feed.xml)
    rss_items = []
    for e in entries:
        dt = datetime.fromisoformat(e["fetched_utc"].replace("Z", "+00:00"))
        link = f"{SITE_URL}/wire/{e['date']}/"
        em = (WIRE / e["date"] / "email.html").read_text(encoding="utf-8").replace("]]>", "]]]]><![CDATA[>")
        rss_items.append(
            f"""  <item>
    <title>Frog Finance Wire No. {e['issue_number']:02d} ({e['date']}): {esc(e['headline'])}</title>
    <link>{link}</link>
    <guid isPermaLink="true">{link}</guid>
    <pubDate>{format_datetime(dt)}</pubDate>
    <description>{esc(e['dek'])}</description>
    <content:encoded><![CDATA[{em}]]></content:encoded>
  </item>"""
        )
    rss_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>Frog Finance — Morning Wire (Pump.fun, Coins &amp; Multi-Chain)</title>
  <link>{SITE_URL}/wire/</link>
  <atom:link href="{SITE_URL}/wire/feed.xml" rel="self" type="application/rss+xml"/>
  <description>Daily Pump.fun &amp; PumpSwap macro tape, Office Noun coins across Solana, Robinhood Chain, BNB, Base &amp; Ethereum, and cross-chain NFT ledger.</description>
  <language>en-us</language>
  <lastBuildDate>{format_datetime(datetime.now(timezone.utc))}</lastBuildDate>
{chr(10).join(rss_items)}
</channel>
</rss>
'''
    (WIRE / "feed.xml").write_text(rss_xml, encoding="utf-8")

    # Wire JSON Feed 1.1 (wire/feed.json)
    jf_items = []
    for e in entries:
        link = f"{SITE_URL}/wire/{e['date']}/"
        item = {
            "id": link,
            "url": link,
            "title": f"Frog Finance Wire No. {e['issue_number']:02d} ({e['date']}): {e['headline']}",
            "summary": e["dek"],
            "content_text": (WIRE / e["date"] / "email.txt").read_text(encoding="utf-8"),
            "content_html": (WIRE / e["date"] / "email.html").read_text(encoding="utf-8"),
            "date_published": e["fetched_utc"],
            "authors": [{"name": "Frog Finance Desk (Office Noun · Codex & Gemini)", "url": SITE_URL}],
            "_frog_wire": {
                "spot_usd": e["spot_usd"],
                "pump_macro": {k: e["pump_macro"][k] for k in ("fees_24h", "dex_all_24h", "pumpswap_24h", "pumpswap_share_pct")},
                "desks": [{"chain": r["chain"], "ticker": r["ticker"], "mcap_usd": r["mcap_usd"], "vol24h_usd": r["vol24h_usd"], "real_quote_backing_usd": r["real_quote_backing_usd"], "address": r["address"]} for r in e["house_coins"]["desks"]],
                "nfts": e["nfts"],
            },
        }
        if (WIRE / e["date"] / "card.png").exists():
            item["image"] = f"{SITE_URL}/wire/{e['date']}/card.png"
        jf_items.append(item)
    jfeed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": "Frog Finance — Morning Wire (Pump.fun, Coins & Multi-Chain)",
        "home_page_url": f"{SITE_URL}/wire/",
        "feed_url": f"{SITE_URL}/wire/feed.json",
        "description": "Daily Pump.fun & PumpSwap macro tape, Office Noun multi-chain coins, and NFT ledger.",
        "icon": f"{SITE_URL}/03-identity/monogram-ink.png",
        "items": jf_items,
    }
    (WIRE / "feed.json").write_text(json.dumps(jfeed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Sync wire link inside root index.html if markers exist
    root_idx = ROOT / "index.html"
    if root_idx.is_file():
        html = root_idx.read_text(encoding="utf-8")
        sm, em = "<!-- WIRE_BANNER_START -->", "<!-- WIRE_BANNER_END -->"
        if sm in html and em in html:
            sol = latest["house_coins"]["desks"][0]
            pm = latest["pump_macro"]
            snippet = (
                f"{sm}"
                f'<section class="wirebar"><div class="wrap spread">'
                f'<div><div class="label" style="color:var(--heat)">Morning Wire · Pump.fun &amp; Multi-Chain Coins · {latest["date"]}</div>'
                f'<p class="fine" style="margin-top:3px">Pump 24h <b>{fmt_usd(pm["dex_all_24h"])}</b> ({fmt_usd(pm["fees_24h"])} fees) · $OFFICENOUN (SOL) <b>{fmt_usd(sol["mcap_usd"])}</b> ({fmt_pct(sol["chg24h"])}) · $OFFICEDESK coverage · <b>Robinhood Chain, BNB Chain, Base &amp; Ethereum</b></p></div>'
                f'<div class="buttons">'
                f'<a href="wire/{latest["date"]}/index.html" class="btn">Read Wire →</a>'
                f'<a href="wire/{latest["date"]}/email.html" class="btn">Wire Email ↗</a>'
                f'<a href="wire/feed.xml" class="btn">Wire RSS ↗</a>'
                f'</div></div></section>'
                f"{em}"
            )
            a = html.index(sm)
            b = html.index(em) + len(em)
            root_idx.write_text(html[:a] + snippet + html[b:], encoding="utf-8")

def main():
    wire_in = os.environ.get("FF_WIRE_JSON")
    onchain_in = os.environ.get("FF_ONCHAIN_JSON")
    if wire_in:
        raw = json.loads(Path(wire_in).read_text(encoding="utf-8"))
        onchain = json.loads(Path(onchain_in).read_text(encoding="utf-8")) if onchain_in and Path(onchain_in).is_file() else {}
    else:
        raw, onchain = fetch_live_wire()

    nft_latest_path = ROOT / "daily" / "latest.json"
    nft_latest = json.loads(nft_latest_path.read_text(encoding="utf-8")) if nft_latest_path.is_file() else None

    existing = sorted(p.name for p in WIRE.iterdir() if p.is_dir() and (p / "data.json").is_file())
    edition_date = os.environ.get("FF_DATE") or datetime.fromisoformat(raw["fetched_utc"].replace("Z", "+00:00")).strftime("%Y-%m-%d")
    if edition_date in existing:
        issue_num = json.loads((WIRE / edition_date / "data.json").read_text(encoding="utf-8"))["issue_number"]
    else:
        issue_num = len(existing) + 1

    summary = summarize_wire(raw, onchain, nft_latest, edition_date, issue_num)
    out_dir = WIRE / edition_date
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "post.txt").write_text(render_post_txt(summary), encoding="utf-8")
    (out_dir / "email.html").write_text(render_email_html(summary), encoding="utf-8")
    (out_dir / "email.txt").write_text(render_email_txt(summary), encoding="utf-8")
    (out_dir / "index.html").write_text(render_web_wire(summary), encoding="utf-8")
    rebuild_wire_index_and_feeds()
    print(json.dumps({
        "built_wire": edition_date,
        "issue": issue_num,
        "headline": summary["headline"],
        "pump_24h_vol": summary["pump_macro"]["dex_all_24h"],
        "officenoun_mcap": summary["house_coins"]["desks"][0]["mcap_usd"],
        "desks": len(summary["house_coins"]["desks"]),
    }, indent=2))

if __name__ == "__main__":
    main()

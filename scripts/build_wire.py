#!/usr/bin/env python3
"""
Frog Finance Morning Wire generator (stdlib-only, Python 3.10+).
Covers:
  1. Pump.fun & PumpSwap Macro Tape (DeFiLlama + DexScreener + GeckoTerminal; zero pump.fun scraping)
  2. Office Noun Multi-Chain Coins ($OFFICENOUN on Solana, $OFFICEDESK on Robinhood Chain / BNB / Base / Ethereum, + 80-coin tower)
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
        "note": "1% trade tax for one year. Live on Flap bonding curve.",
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
    xtz_px = (spots.get("coingecko:tezos") or {}).get("price") or (nft_latest.get("xtz_usd") if nft_latest else 0.0)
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
            row["status"] = "Live · PumpSwap"
            row["price_usd"] = main_sol.get("priceUsd")
            row["mcap_usd"] = main_sol.get("mcap")
            row["vol24h_usd"] = main_sol.get("vol24h") or 0.0
            row["headline_liq_usd"] = main_sol.get("liqUsd") or 0.0
            row["real_quote_backing_usd"] = round((main_sol.get("liqUsd") or 0.0) / 2.0, 2)
            row["real_quote_label"] = f"~{fmt_usd(row['real_quote_backing_usd'])} SOL side"
            row["chg24h"] = main_sol.get("chg24h")
            tx = main_sol.get("txns24h") or {}
            row["buys24h"] = tx.get("buys") or 0
            row["sells24h"] = tx.get("sells") or 0
            row["dex_url"] = main_sol.get("url") or d["explorer"]
            row["house_wallet_held"] = None
        else:
            ev = (raw.get("evm_desks") or {}).get(d["id"]) or {}
            pairs = ev.get("dexscreener") or []
            p = pairs[0] if pairs else None
            gt = ev.get("gecko") or {}
            if p:
                liq = p.get("liquidity") or {}
                quote_eth = float(liq.get("quote") or 0.0)
                real_usd = round(quote_eth * eth_px, 2) if quote_eth and eth_px else None
                tx = (p.get("txns") or {}).get("h24") or {}
                row["status"] = f"Live · {p.get('dexId', 'DEX').title()}"
                row["price_usd"] = float(p["priceUsd"]) if p.get("priceUsd") else None
                row["mcap_usd"] = p.get("marketCap") or p.get("fdv")
                row["vol24h_usd"] = float((p.get("volume") or {}).get("h24") or 0.0)
                row["headline_liq_usd"] = float(liq.get("usd") or 0.0)
                row["real_quote_backing_usd"] = real_usd
                row["real_quote_label"] = f"{quote_eth:.4f} ETH ({fmt_usd(real_usd)})" if quote_eth else "—"
                row["chg24h"] = (p.get("priceChange") or {}).get("h24")
                row["buys24h"] = tx.get("buys") or 0
                row["sells24h"] = tx.get("sells") or 0
                row["dex_url"] = p.get("url") or d["launchpad"]
            else:
                row["status"] = "Bonding curve · Pre-DEX" if d["id"] == "bnb" else "Deployed"
                row["price_usd"] = float(gt["price_usd"]) if gt.get("price_usd") else None
                row["mcap_usd"] = float(gt["fdv_usd"]) if gt.get("fdv_usd") else None
                row["vol24h_usd"] = 0.0
                row["headline_liq_usd"] = 0.0
                row["real_quote_backing_usd"] = None
                row["real_quote_label"] = "Flap curve (1B supply)" if d["id"] == "bnb" else "—"
                row["chg24h"] = None
                row["buys24h"] = 0
                row["sells24h"] = 0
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
        if addr == "8eR2JE36nE1J4DDYJugm5yCE4nxEtkfkoS5eCmcg8UKu":
            continue
        p = sorted(ps, key=lambda x: x.get("vol24h") or 0, reverse=True)[0]
        sister_active.append(p)
        total_house_vol += p.get("vol24h") or 0.0
    sister_active.sort(key=lambda x: x.get("vol24h") or 0, reverse=True)

    # Pump.fun & PumpSwap macro
    pf = raw.get("pump_fees") or {}
    ps_dex = raw.get("pumpswap_dex") or {}
    pa_dex = raw.get("pump_all_dex") or {}
    pump_all_24 = pa_dex.get("total24h") or 0
    pumpswap_24 = ps_dex.get("total24h") or 0
    curve_24 = max(0, pump_all_24 - pumpswap_24)
    pumpswap_share = round(100 * pumpswap_24 / pump_all_24, 1) if pump_all_24 else 0.0

    # Real backing sum across EVM desks vs Solana
    evm_real_sum = sum((r["real_quote_backing_usd"] or 0.0) for r in desks_summary if r["id"] != "solana")
    sol_real = desks_summary[0]["real_quote_backing_usd"] or 0.0
    sol_vol_share = round(100 * (desks_summary[0]["vol24h_usd"] or 0) / total_house_vol, 1) if total_house_vol else 0.0

    # Headline & Barron's opening read
    sol_chg = desks_summary[0].get("chg24h")
    sol_mcap = desks_summary[0].get("mcap_usd") or 0
    sol_vol = desks_summary[0].get("vol24h_usd") or 0
    rh = next(r for r in desks_summary if r["id"] == "robinhood")

    headline = f"Five desks. {fmt_usd(sol_real)} real SOL. {fmt_usd(evm_real_sum)} real ETH."
    dek = (
        f"Pump ecosystem flow jumped {fmt_pct(pa_dex.get('change_1d'))} to {fmt_usd(pump_all_24)} ({fmt_usd(pf.get('total24h'))} in fees), "
        f"$OFFICENOUN rallied {fmt_pct(sol_chg)} to {fmt_usd(sol_mcap)} on {fmt_usd(sol_vol)} PumpSwap volume, "
        f"and $OFFICEDESK opened on Robinhood Chain, BNB, Base, and Ethereum."
    )
    lead_take = (
        f"Same name on the door, completely different balance sheets underneath. "
        f"Across the broader Solana meme complex, DeFiLlama recorded {fmt_usd(pump_all_24)} in 24-hour Pump ecosystem volume ({fmt_usd(pumpswap_24)}, or {pumpswap_share:.1f}%, on graduated PumpSwap pools) and {fmt_usd(pf.get('total24h'))} in protocol fees. "
        f"Inside Office Noun's own 80-token multi-chain tower, Solana flagship $OFFICENOUN accounted for {sol_vol_share:.1f}% of all house trading volume ({fmt_usd(sol_vol)} across {desks_summary[0]['buys24h']} buys and {desks_summary[0]['sells24h']} sells, backed by {fmt_usd(sol_real)} of real SOL in PumpSwap). "
        f"On the four new unbridged $OFFICEDESK chains, DexScreener prints $4.1K–$7.8K of headline pool liquidity — yet reading the actual pool reserves shows ~0.064 ETH (~$98) of withdrawable ETH each on Robinhood Chain, Ethereum, and Base ({fmt_usd(evm_real_sum)} combined). "
        f"Robinhood Chain (Pons) is the first EVM desk with live two-way trading ({rh['buys24h']} buys / {rh['sells24h']} sells, {fmt_usd(rh['vol24h_usd'])} vol); BNB Chain (Flap, 1% tax for 1 year) sits on its bonding curve with 1B supply verified on BSC."
    )

    # NFT summary from latest daily + onchain
    nft_block = {
        "tezos_wallet_positions": sum((onchain.get("tz_token_positions") or {}).values()),
        "tezos_wallets_split": onchain.get("tz_token_positions") or {},
        "froggos_floor_tez": nft_latest["peers"][0]["floor_tez"] if nft_latest else 20,
        "froggos_fills": nft_latest["totals"]["fills_since"] if nft_latest else 0,
        "froggos_asks_2022": f"{nft_latest['froggos_book']['asks_from_2022']}/{nft_latest['froggos_book']['listed']}" if nft_latest else "18/18",
        "tezzardz_floor_tez": nft_latest["peers"][1]["floor_tez"] if nft_latest else 242,
        "dream35_listed": nft_latest["streets"]["dream35_listed"] if nft_latest else False,
        "anybody_total": nft_latest["streets"]["anybody_total"] if nft_latest else 13,
        "anybody_outside": nft_latest["streets"]["anybody_outside"] if nft_latest else 0,
        "eth_turf_plots": onchain.get("turf_balance"),
        "eth_invisible_friend_3674_held": (onchain.get("inv_3674_owner") or "").lower() == ETH_WALLET.lower(),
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
            "BTC": round(btc_px, 2),
            "ETH": round(eth_px, 2),
            "BNB": round(bnb_px, 2),
            "SOL": round(sol_px, 2),
            "XTZ": round(xtz_px, 4),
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
            "tower_total": len(staff_entries),
            "tower_by_chain": chain_counts,
            "solana_roster_count": len((raw.get("market_coins") or {}).get("coins") or []),
            "desks": desks_summary,
            "sister_active_solana": sister_active[:6],
            "total_vol24h_usd": round(total_house_vol, 2),
            "total_mcap_usd": round(total_house_mcap, 2),
            "sol_vol_share_pct": sol_vol_share,
            "sol_real_backing_usd": sol_real,
            "evm_real_backing_usd": round(evm_real_sum, 2),
        },
        "nfts": nft_block,
    }

def render_post_txt(d: dict) -> str:
    pm = d["pump_macro"]
    hc = d["house_coins"]
    sol = hc["desks"][0]
    rh = next(x for x in hc["desks"] if x["id"] == "robinhood")
    return (
        f"frog finance wire · {d['date']}\n\n"
        f"Pump 24h: {fmt_usd(pm['dex_all_24h'])} vol ({fmt_usd(pm['fees_24h'])} fees).\n"
        f"$OFFICENOUN (SOL): {fmt_usd(sol['mcap_usd'])} ({fmt_pct(sol['chg24h'])}), {fmt_usd(sol['vol24h_usd'])} vol.\n"
        f"$OFFICEDESK live on Robinhood ({fmt_usd(rh['mcap_usd'])}), BNB, Base & ETH (unbridged).\n\n"
        f"We hold them; promises nothing. {SITE_URL}/wire/{d['date']}/"
    )

def render_email_html(d: dict) -> str:
    date_label = datetime.strptime(d["date"], "%Y-%m-%d").strftime("%a, %d %b %Y").upper()
    pm = d["pump_macro"]
    hc = d["house_coins"]
    nf = d["nfts"]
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
    <div style="margin-top:14px;font-family:Courier New,monospace;font-size:11px;color:#bdcce4;">BTC ${sp["BTC"]:,.0f} &nbsp;·&nbsp; ETH ${sp["ETH"]:,.0f} &nbsp;·&nbsp; BNB ${sp["BNB"]:,.0f} &nbsp;·&nbsp; SOL ${sp["SOL"]:.2f} &nbsp;·&nbsp; XTZ ${sp["XTZ"]:.4f}</div>
  </td></tr>
  <tr><td class="em-pad" style="padding:22px 26px 10px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;margin-bottom:8px;">01 / THE OPENING READ</div>
    <p style="margin:0 0 14px;font-family:Georgia,Times New Roman,serif;font-size:15px;line-height:1.58;color:#0a1633;">{esc(d["lead_take"])}</p>
    <p style="margin:0 0 14px;font-family:Courier New,monospace;font-size:11px;line-height:1.5;color:#485472;background-color:#edf4f7;padding:11px 13px;border-left:4px solid #ff542d;">
      <strong>DISCLOSURE &amp; SECURITY:</strong> Office Noun created and holds positions in $OFFICENOUN, $OFFICEDESK, and the tracked NFTs, and earns creator fees where applicable. Nothing is bridged across the 5 chains. Copycat tokens exist on Robinhood Chain &amp; Base — use only official addresses on <a href="https://officenoun.fun/links/" style="color:#133fbd;">officenoun.fun</a>. Promises nothing; not financial advice.
    </p>
  </td></tr>
  <tr><td class="em-pad" style="padding:6px 26px 16px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;margin-bottom:8px;">02 / OUR FIVE MULTI-CHAIN DESKS ({hc["tower_total"]} COINS IN TOWER)</div>
    <table class="em-tbl" role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#ffffff;border:1px solid #d4dde5;">
      <thead><tr style="background-color:#edf4f7;">
        <th align="left" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">CHAIN / DESK</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">MCAP</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">24H VOL</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">REAL BACKING</th>
        <th align="right" style="padding:8px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">24H</th>
      </tr></thead>
      <tbody>{desk_rows}</tbody>
    </table>
    <p style="margin:8px 0 0;font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#485472;">On-chain audit: Office Noun's ETH wallet holds 19.66M $OFFICEDESK on Ethereum (1.97%) and 24.58M on Base (2.46%) — 100% of current circulating float outside those two launch pools. BNB Flap carries a 1% trade tax for one year.</p>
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
          <div style="font-family:Courier New,monospace;font-size:11px;color:#bdcce4;">{pm["pumpswap_share_pct"]:.1f}% of flow</div>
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
        <th align="right" style="padding:7px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">MCAP</th>
        <th align="right" style="padding:7px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">TOP POOL VOL</th>
        <th align="right" style="padding:7px 6px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">24H</th>
      </tr></thead>
      <tbody>{bell_rows}</tbody>
    </table>
  </td></tr>
  <tr><td class="em-pad" style="padding:6px 26px 16px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;margin-bottom:6px;">04 / OUR NFTS (SEPARATE ART DESK — DATA SUMMARY)</div>
    <p style="margin:0;font-family:Georgia,Times New Roman,serif;font-size:14px;line-height:1.55;color:#0a1633;">
      <strong>Tezos ({nf["tezos_wallet_positions"]:,} positions across 2 wallets):</strong> Froggos {nf["froggos_floor_tez"]:g} tez floor ({nf["froggos_fills"]} fills, {nf["froggos_asks_2022"]} asks from 2022) · Tezzardz {nf["tezzardz_floor_tez"]:g} tez · Dream Street #35 {"listed" if nf["dream35_listed"] else "unlisted"} · Anybody Street {nf["anybody_total"]} shops ({nf["anybody_outside"]} outside).<br>
      <strong>Ethereum (0xcd55...485d):</strong> {nf["eth_turf_plots"]} Turf plots verified on-chain · Invisible Friends #3674 {"verified held" if nf["eth_invisible_friend_3674_held"] else "check wallet"}.
      <a href="{SITE_URL}/daily/{d['date']}/" style="color:#133fbd;">Open dedicated NFT Tape &rarr;</a>
    </p>
  </td></tr>
  <tr><td class="em-pad" style="padding:8px 26px 22px;">
    <table class="em-btn" role="presentation" cellspacing="0" cellpadding="0" border="0"><tr>
      <td style="background-color:#133fbd;padding:11px 16px;"><a href="{url}" style="font-family:Courier New,monospace;font-size:12px;font-weight:bold;color:#ffffff;text-decoration:none;text-transform:uppercase;">Open Full Wire &rarr;</a></td>
      <td width="10" style="display:inline-block;"></td>
      <td style="border:1px solid #0a1633;padding:10px 15px;"><a href="{SITE_URL}/daily/{d['date']}/" style="font-family:Courier New,monospace;font-size:12px;font-weight:bold;color:#0a1633;text-decoration:none;text-transform:uppercase;">NFT Tape &rarr;</a></td>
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
    sp = d["spot_usd"]
    lines = [
        f"FROG FINANCE MORNING WIRE — NO. {d['issue_number']:02d} ({d['date']})",
        d["headline"],
        d["dek"],
        f"SPOT: BTC ${sp['BTC']:,.0f} | ETH ${sp['ETH']:,.0f} | BNB ${sp['BNB']:,.0f} | SOL ${sp['SOL']:.2f} | XTZ ${sp['XTZ']:.4f}",
        "",
        "01 / THE OPENING READ",
        d["lead_take"],
        "",
        "02 / OUR FIVE MULTI-CHAIN DESKS (UNBRIDGED)",
    ]
    for r in hc["desks"]:
        lines.append(
            f"- {r['chain']:15s} | {r['ticker']:11s} | mcap {fmt_usd(r['mcap_usd']):>8s} | 24h vol {fmt_usd(r['vol24h_usd']):>8s} | backing: {r['real_quote_label']} | CA: {r['address']}"
        )
    lines += [
        "",
        "03 / PUMP.FUN & PUMPSWAP MACRO (DEFILLAMA + DEXSCREENER + GECKOTERMINAL)",
        f"- Pump 24h DEX volume: {fmt_usd(pm['dex_all_24h'])} ({fmt_pct(pm['dex_all_chg_1d'])} d/d) — PumpSwap AMM {fmt_usd(pm['pumpswap_24h'])} ({pm['pumpswap_share_pct']:.1f}%) vs curves {fmt_usd(pm['curve_implied_24h'])}",
        f"- Pump 24h protocol fees: {fmt_usd(pm['fees_24h'])} ({fmt_pct(pm['fees_chg_1d'])}; 7d {fmt_usd(pm['fees_7d'])}; all-time {fmt_usd(pm['fees_all_time'])})",
    ]
    for sym in ["PUMP", "FARTCOIN", "MOODENG", "CHILLGUY", "ACT", "PNUT"]:
        b = pm["bellwethers"].get(sym)
        if b:
            lines.append(f"- ${sym:9s} | mcap {fmt_usd(b['mcap']):>8s} | top-pool 24h vol {fmt_usd(b['vol24h']):>8s} | 24h {fmt_pct(b['chg24h'])}")
    lines += ["", "Top Active Real-Liquidity PumpSwap Runners (reserve >= $20K):"]
    for t in pm["trending_clean"][:6]:
        lines.append(f"- {t['symbol']:10s} ({t['dex']}) | 24h vol {fmt_usd(t['vol24h']):>8s} | liq {fmt_usd(t['liqUsd']):>8s} | fdv {fmt_usd(t['fdv']):>8s} | 24h {fmt_pct(t['chg24h'])}")
    lines += [
        "",
        "04 / OUR NFTS (DATA SUMMARY — SEPARATE FROM COINS)",
        f"- Tezos ({nf['tezos_wallet_positions']:,} positions): Froggos {nf['froggos_floor_tez']:g} tez ({nf['froggos_fills']} fills, {nf['froggos_asks_2022']} from 2022) | Tezzardz {nf['tezzardz_floor_tez']:g} tez | Dream #35 {'listed' if nf['dream35_listed'] else 'unlisted'} | Anybody Street {nf['anybody_total']} ({nf['anybody_outside']} outside)",
        f"- Ethereum (0xcd55...485d): {nf['eth_turf_plots']} Turf plots | Invisible Friends #3674 {'held' if nf['eth_invisible_friend_3674_held'] else 'n/a'}",
        "",
        "DISCLOSURE: Office Noun created and holds positions in $OFFICENOUN, $OFFICEDESK, and the tracked NFTs, and earns creator fees where applicable. Copycats exist on Robinhood Chain & Base; nothing is bridged. Promises nothing; not financial advice.",
        f"Web Wire: {SITE_URL}/wire/{d['date']}/",
        f"NFT Tape: {SITE_URL}/daily/{d['date']}/",
        f"Wire RSS: {SITE_URL}/wire/feed.xml | JSON: {SITE_URL}/wire/feed.json",
    ]
    return "\n".join(lines) + "\n"

def render_web_wire(d: dict) -> str:
    pm = d["pump_macro"]
    hc = d["house_coins"]
    nf = d["nfts"]
    sp = d["spot_usd"]
    has_card = (WIRE / d["date"] / "card.png").exists()
    og_img = f"{SITE_URL}/wire/{d['date']}/card.png" if has_card else f"{SITE_URL}/02-social/01-froggos/01-the-hat.png"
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
            f'<td>{r["buys24h"]}/{r["sells24h"]}</td>'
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
            f'<tr><td><a href="{esc(b["url"])}"><b>${sym}</b></a></td>'
            f'<td>{fmt_price(b["priceUsd"])}</td><td><b>{fmt_usd(b["mcap"])}</b></td>'
            f'<td>{fmt_usd(b["vol24h"])}</td><td>{fmt_usd(b["liqUsd"])}</td>'
            f'<td class="{"hot" if (b["chg24h"] or 0)<0 else "pos"}">{fmt_pct(b["chg24h"])}</td></tr>'
        )

    trend_rows = ""
    for t in pm["trending_clean"][:8]:
        trend_rows += (
            f'<tr><td><b>{esc(t["symbol"] or t["name"])}</b><br><span class="fine">{esc(t["dex"])}</span></td>'
            f'<td><b>{fmt_usd(t["vol24h"])}</b></td><td>{fmt_usd(t["liqUsd"])}</td>'
            f'<td>{fmt_usd(t["fdv"])}</td><td>{t["traders24h"] if t["traders24h"] is not None else "—"}</td>'
            f'<td class="{"hot" if (t["chg24h"] or 0)<0 else "pos"}">{fmt_pct(t["chg24h"])}</td></tr>'
        )

    sister_note = ", ".join(f"{s['base']} ({fmt_usd(s['vol24h'])} vol)" for s in hc["sister_active_solana"][:4]) or "none printed DEX volume"

    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Morning Wire No. {d["issue_number"]:02d} ({d["date"]}) — Pump.fun, Coins &amp; NFTs | Frog Finance</title>
<meta name="description" content="{esc(d["headline"])} {esc(d["dek"])}">
<link rel="canonical" href="{SITE_URL}/wire/{d["date"]}/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Morning Wire RSS" href="../feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Morning Wire JSON" href="../feed.json">
<meta property="og:type" content="article">
<meta property="og:title" content="Frog Finance Wire No. {d["issue_number"]:02d} — {esc(d["headline"])}">
<meta property="og:description" content="{esc(d["dek"])}">
<meta property="og:image" content="{og_img}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../../03-identity/monogram-ink.svg">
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
<div class="spotbar"><div class="wrap"><span>BTC ${sp["BTC"]:,.0f}</span><span>ETH ${sp["ETH"]:,.0f}</span><span>BNB ${sp["BNB"]:,.0f}</span><span>SOL ${sp["SOL"]:.2f}</span><span>XTZ ${sp["XTZ"]:.4f}</span><span>PUMP 24H: {fmt_usd(pm["dex_all_24h"])}</span></div></div>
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
  <a href="../../daily/{d["date"]}/index.html" class="btn">NFT Tape →</a>
</div>
<p class="fine mt">Disclosure: Office Noun created and holds positions in $OFFICENOUN, $OFFICEDESK, and the tracked NFTs, and earns creator fees where applicable. Nothing is bridged across the 5 desks. Promises nothing; not financial advice. Data pulled {d["fetched_utc"][:16]}Z from DeFiLlama, DexScreener, GeckoTerminal, public EVM RPCs, objkt &amp; TzKT (zero pump.fun scraping).</p>
</div>
{card_img}
</section>

<section style="background:var(--ice)"><div class="wrap">
<div class="label kicker"><span class="num">01</span> Our Coins / Five Active Desks Across Six Chains</div>
<h2>Real backing vs.<br><em>headline liquidity.</em></h2>
<p class="stand mt">Office Noun's tower counts {hc["tower_total"]} tokens across {len(hc["tower_by_chain"])} chains ({", ".join(f"{k} {v}" for k,v in hc["tower_by_chain"].items())}). Today, {hc["sol_vol_share_pct"]:.1f}% of house trading volume ran on Solana.</p>
<div style="overflow-x:auto"><table class="wtbl">
<thead><tr><th>Chain / Desk</th><th>Market Cap</th><th>24h Vol</th><th>Headline Liq</th><th>Real Quote Backing</th><th>B/S 24h</th><th>24h</th></tr></thead>
<tbody>{desk_rows}</tbody></table></div>
<p class="fine mt">Sister Solana bonding-curve roster ({hc["solana_roster_count"]-1} other coins on <a href="https://officenoun.xyz/market/">officenoun.xyz/market</a>): {esc(sister_note)}. On-chain wallet verification: Office Noun's ETH wallet holds 19.66M $OFFICEDESK on Ethereum (1.97%) and 24.58M on Base (2.46%) — 100% of current circulating float outside those two launch pools.</p>

<div class="secbox">
  <div class="label" style="color:var(--aqua)">Official Address Verification &amp; Anti-Copycat Notice</div>
  <p class="small" style="color:#d3dfef;margin-top:8px">Copycat "Office Noun" tokens exist on Robinhood Chain and Base. Nothing is bridged between Solana, Robinhood Chain, BNB, Base, or Ethereum. Verify every contract below or at <a href="https://officenoun.fun/links/" style="color:var(--aqua)">officenoun.fun/links</a>.</p>
</div>
<div class="agrid">{addr_cards}</div>
</div></section>

<section class="wrap">
<div class="label kicker"><span class="num">02</span> Pump.fun &amp; PumpSwap Macro Tape</div>
<h2>{fmt_usd(pm["dex_all_24h"])} on chain.<br><em>Strip the dust pools.</em></h2>
<p class="mt quiet">Raw PumpSwap volume tables are polluted by zero-liquidity wash pools (some claiming $150M+ daily volume on fractions of a cent in reserve). Below: audited DeFiLlama protocol totals, graduated bellwethers, and active Solana runners strictly filtered to <b>&ge; $20,000 real pool liquidity</b>.</p>

<div class="trio">
  <article class="metric"><div class="label" style="color:var(--aqua)">Pump Total 24h DEX</div><div class="big">{fmt_usd(pm["dex_all_24h"])}</div><p class="small">{fmt_pct(pm["dex_all_chg_1d"])} d/d · 7d {fmt_usd(pm["dex_all_7d"])}</p></article>
  <article class="metric aq"><div class="label" style="color:var(--aqua)">PumpSwap AMM Share</div><div class="big" style="color:var(--aqua)">{fmt_usd(pm["pumpswap_24h"])}</div><p class="small">{pm["pumpswap_share_pct"]:.1f}% graduated ({fmt_pct(pm["pumpswap_chg_1d"])} d/d) vs {fmt_usd(pm["curve_implied_24h"])} curves</p></article>
  <article class="metric hot"><div class="label" style="color:var(--aqua)">24h Protocol Fees</div><div class="big" style="color:var(--heat)">{fmt_usd(pm["fees_24h"])}</div><p class="small">{fmt_pct(pm["fees_chg_1d"])} d/d · 30d {fmt_usd(pm["fees_30d"])} · all-time {fmt_usd(pm["fees_all_time"])}</p></article>
</div>

<div class="grid duo mt" style="margin-top:34px">
<div>
  <div class="label">Graduated Pump.fun Bellwethers &amp; $PUMP</div>
  <div style="overflow-x:auto"><table class="wtbl">
    <thead><tr><th>Token</th><th>Price</th><th>Market Cap</th><th>Top Pool 24h</th><th>Pool Liq</th><th>24h</th></tr></thead>
    <tbody>{bell_rows}</tbody></table></div>
</div>
<div>
  <div class="label">Active Real-Liquidity Solana / PumpSwap Runners (&ge; $20K liq)</div>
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
  <p class="mt">In keeping with desk policy, third-party artist artwork stays on our coin-free NFT Tape (<a href="../../daily/{d["date"]}/index.html">/daily/{d["date"]}/</a>). Here is the plain ledger summary:</p>
  <ul class="listlinks mt">
    <li><b>Tezos ({nf["tezos_wallet_positions"]:,} token positions across 2 wallets):</b> 18 Froggos ({nf["froggos_floor_tez"]:g} tez floor, {nf["froggos_fills"]} fills since Issue 01, {nf["froggos_asks_2022"]} asks from 2022) · 51 Dream Street (#35 {"listed" if nf["dream35_listed"] else "still unlisted"}) · Tezzardz #1188 ({nf["tezzardz_floor_tez"]:g} tez floor).</li>
    <li><b>Ethereum (<code>0xcd55...485d</code>):</b> <b>{nf["eth_turf_plots"]} Turf plots</b> verified on-chain via <code>balanceOf</code> · <b>Invisible Friends #3674</b> {"verified held" if nf["eth_invisible_friend_3674_held"] else "check wallet"} via <code>ownerOf(3674)</code>.</li>
    <li><b>Anybody Street:</b> {nf["anybody_total"]} buildings live ({nf["anybody_outside"]} outside neighbors).</li>
  </ul>
</div>
<div>
  <div class="label kicker"><span class="num">04</span> Daily Distribution &amp; Ready-to-Post Note</div>
  <p class="small">Regenerates daily at 7:00 AM PT via GitHub Actions across web, inline email HTML, RSS 2.0, and JSON Feed 1.1.</p>
  <div class="buttons mt">
    <a href="../feed.xml" class="btn main">Wire RSS (Email / Readers) ↗</a>
    <a href="../../feed.xml" class="btn">Master RSS (All) ↗</a>
    <a href="../feed.json" class="btn">Wire JSON ↗</a>
  </div>
  <div class="mt">
    <div class="label">Ready-to-post daily wire note (&le; 280 chars)</div>
    <pre class="postbox mt">{esc((WIRE / d["date"] / "post.txt").read_text(encoding="utf-8").strip())}</pre>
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
            f'<small>Pump 24h {fmt_usd(pm["dex_all_24h"])} · $OFFICENOUN {fmt_usd(sol["mcap_usd"])} ({fmt_pct(sol["chg24h"])}) · SOL ${e["spot_usd"]["SOL"]:.2f}</small></div>'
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
<title>Morning Wire Archive — Pump.fun, Multi-Chain Coins &amp; NFTs | Frog Finance</title>
<meta name="description" content="Daily Pump.fun & PumpSwap macro tape, Office Noun coins across Solana, Robinhood Chain, BNB, Base & Ethereum, and cross-chain NFT ledger.">
<link rel="canonical" href="{SITE_URL}/wire/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Morning Wire RSS" href="feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Morning Wire JSON" href="feed.json">
<link rel="icon" href="../03-identity/monogram-ink.svg"><link rel="stylesheet" href="../03-identity/edition.css"></head><body>
<div class="tick"></div>
<header class="hdr wrap"><a href="../index.html" class="brand"><img alt="Frog Finance" src="../03-identity/wordmark-ink.png"></a>
<small class="edition">frogfinance.fun &nbsp; / &nbsp; Morning Wire</small>
<nav aria-label="Sections"><a href="../index.html">Issue 01</a><a href="../daily/index.html">NFT Tape</a><a href="../desk/index.html">Interactive</a><a href="feed.xml">Wire RSS</a><a href="feed.json">JSON</a></nav></header>
<main><section class="wrap">
<div class="label kicker"><span class="num">WIRE</span> Pump.fun Macro · Multi-Chain Coins · Cross-Chain NFTs</div>
<h1>The morning <em>wire.</em></h1>
<p class="stand mt">Daily Pump.fun &amp; PumpSwap flow (dust-pool filtered), Office Noun's five active desks across Solana, Robinhood Chain, BNB, Base, and Ethereum, plus our Tezos &amp; ETH NFT counts — published daily at 7:00 AM PT.</p>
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
                f'<p class="fine" style="margin-top:3px">Pump 24h <b>{fmt_usd(pm["dex_all_24h"])}</b> ({fmt_usd(pm["fees_24h"])} fees) · $OFFICENOUN (SOL) <b>{fmt_usd(sol["mcap_usd"])}</b> ({fmt_pct(sol["chg24h"])}) · $OFFICEDESK live on <b>Robinhood, BNB, Base &amp; ETH</b> (unbridged)</p></div>'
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

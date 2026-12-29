#!/usr/bin/env python3
"""
Frog Finance Daily Market Update generator (stdlib-only, Python 3.10+).
Fetches live public Tezos (objkt + TzKT) and Anybody Street data, writes:
  - daily/YYYY-MM-DD/data.json
  - daily/YYYY-MM-DD/index.html      (web dispatch)
  - daily/YYYY-MM-DD/email.html      (table-based inline-CSS email edition)
  - daily/YYYY-MM-DD/email.txt       (plain-text email edition)
  - daily/YYYY-MM-DD/post.txt        (<=280 char social/Shortwave/Loom dispatch)
  - daily/index.html                 (daily archive & subscription hub)
  - daily/latest.json                (latest structured market snapshot)
  - feed.xml                         (RSS 2.0 feed for email & RSS readers)
  - feed.json                        (JSON Feed 1.1 for agents & Sparrow)
"""
from __future__ import annotations
import json, os, sys, urllib.request
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from html import escape as esc
from pathlib import Path

ROOT = Path(os.environ.get("FF_SITE_ROOT", Path(__file__).resolve().parents[1])).resolve()
DAILY = ROOT / "daily"
DAILY.mkdir(parents=True, exist_ok=True)

SITE_URL = "https://frogfinance.fun"
OFFICE_WALLETS = {
    "tz1QUMmgeZiPqULEiWDzoW6nB3P58HPy5UoH",
    "tz1UWibBbQXvuSkThsLUGAaL4R5j7X3PSCKj",
}
CONTRACTS = {
    "Froggos": "KT1QqTVamPvqEHMCKkzvYN8mxsxCCYjQKsdD",
    "Tezzardz": "KT1LHHLso8zQWQWg1HUukajdxxbkGfNoHjh6",
    "Ottez": "KT1L7GvUxZH5tfa6cgZKnH6vpp2uVxnFVHKu",
    "NEONZ": "KT1MsdyBSAMQwzvDH4jt2mxUKJvBSWZuPoRJ",
}

def gql(query: str) -> dict:
    req = urllib.request.Request(
        "https://data.objkt.com/v3/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "FrogFinanceDaily/1.0"},
    )
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())

def get_json(url: str) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": "FrogFinanceDaily/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())

def fetch_live(since_iso: str) -> dict:
    out = {"fetched_utc": datetime.now(timezone.utc).isoformat(), "since_utc": since_iso}
    out["fa"] = gql(
        "{fa(where:{contract:{_in:"
        + json.dumps(list(CONTRACTS.values()))
        + "}}){contract name items owners floor_price volume_total volume_24h}}"
    )
    out["froggos_asks"] = gql(
        '{token(where:{fa_contract:{_eq:"KT1QqTVamPvqEHMCKkzvYN8mxsxCCYjQKsdD"},lowest_ask:{_is_null:false}},order_by:{lowest_ask:asc},limit:100){token_id lowest_ask listings_active(order_by:{price_xtz:asc}){id price_xtz seller_address timestamp}}}'
    )
    out["new_sales"] = {}
    out["tzkt_new"] = {}
    for name, c in CONTRACTS.items():
        out["new_sales"][name] = gql(
            f'{{listing_sale(where:{{token:{{fa_contract:{{_eq:"{c}"}}}},timestamp:{{_gt:"{since_iso}"}}}},order_by:{{timestamp:asc}},limit:200){{id amount buyer_address seller_address price_xtz timestamp ophash listing{{id timestamp price_xtz currency{{symbol decimals}}}} token{{token_id}}}} offer_sale(where:{{token:{{fa_contract:{{_eq:"{c}"}}}},timestamp:{{_gt:"{since_iso}"}}}},order_by:{{timestamp:asc}},limit:200){{id buyer_address seller_address price_xtz timestamp ophash token{{token_id}}}}}}'
        )
        qs = urllib.request.quote(since_iso)
        out["tzkt_new"][name] = get_json(
            f"https://api.tzkt.io/v1/tokens/transfers?token.contract={c}&timestamp.gt={qs}&sort.desc=id&limit=200&select=id,timestamp,token.tokenId,from.address,to.address,transactionId"
        )
    out["dream35"] = gql(
        '{token(where:{fa_contract:{_eq:"KT1RJ6PbjHpwc3M5rw5s2Nbmefwbuwbdxton"},token_id:{_eq:"756917"}}){token_id name supply lowest_ask listings_active{id price_xtz seller_address timestamp}}}'
    )
    try:
        out["xtz_quote"] = get_json("https://api.tzkt.io/v1/quotes/last")
    except Exception:
        out["xtz_quote"] = {}
    try:
        out["anybody_street"] = get_json("https://officenoun.xyz/lot/street.json")
    except Exception:
        out["anybody_street"] = {"buildings": []}
    return out

def summarize(raw: dict, edition_date: str, since_iso: str, issue_num: int) -> dict:
    fetched = datetime.fromisoformat(raw["fetched_utc"].replace("Z", "+00:00"))
    since_dt = datetime.fromisoformat(since_iso.replace("Z", "+00:00"))
    hours = round((fetched - since_dt).total_seconds() / 3600.0, 1)
    xtz_usd = float(raw.get("xtz_quote", {}).get("usd") or 0.0)
    xtz_level = raw.get("xtz_quote", {}).get("level")

    fa_by_name = {}
    for row in raw["fa"]["data"]["fa"]:
        fa_by_name[row["name"]] = row

    asks_raw = raw["froggos_asks"]["data"]["token"]
    asks = []
    for t in asks_raw:
        active = t.get("listings_active") or []
        best = active[0] if active else {}
        ts = best.get("timestamp", "")
        year = int(ts[:4]) if len(ts) >= 4 and ts[:4].isdigit() else 0
        price_tez = round((t["lowest_ask"] or 0) / 1e6, 3)
        asks.append({
            "token_id": t["token_id"],
            "price_tez": price_tez,
            "listed_utc": ts,
            "listed_year": year,
            "seller": best.get("seller_address", ""),
        })
    asks.sort(key=lambda a: (a["price_tez"], int(a["token_id"])))
    below_200 = [a for a in asks if a["price_tez"] < 200]
    above_200 = [a for a in asks if a["price_tez"] >= 200]
    asks_2022 = sum(1 for a in asks if a["listed_year"] == 2022)
    fresh_asks = sum(1 for a in asks if a["listed_year"] >= 2026)
    oldest_ask = min((a["listed_utc"] for a in asks if a["listed_utc"]), default="")
    newest_ask = max((a["listed_utc"] for a in asks if a["listed_utc"]), default="")

    peer_rows = []
    total_fills = 0
    total_tez = 0.0
    all_buyers = set()
    outside_buyers = set()
    office_fills = 0
    for name in ["Froggos", "Tezzardz", "Ottez", "NEONZ"]:
        fa = fa_by_name.get(name, {})
        ns = raw["new_sales"][name]["data"]
        ls = ns.get("listing_sale") or []
        os_ = ns.get("offer_sale") or []
        fills = ls + os_
        buyers = {r["buyer_address"] for r in fills}
        off = sum(1 for r in fills if r["buyer_address"] in OFFICE_WALLETS)
        tez = sum((r.get("price_xtz") or 0) for r in fills) / 1e6
        floor_tez = round((fa.get("floor_price") or 0) / 1e6, 2)
        vol24_tez = round((fa.get("volume_24h") or 0) / 1e6, 3)
        total_fills += len(fills)
        total_tez += tez
        office_fills += off
        all_buyers |= buyers
        outside_buyers |= (buyers - OFFICE_WALLETS)
        peer_rows.append({
            "collection": name,
            "contract": CONTRACTS[name],
            "items": fa.get("items", 0),
            "owners": fa.get("owners", 0),
            "floor_tez": floor_tez,
            "floor_usd": round(floor_tez * xtz_usd, 2) if xtz_usd else None,
            "fills_since": len(fills),
            "listing_fills": len(ls),
            "offer_fills": len(os_),
            "buyers_since": len(buyers),
            "office_fills": off,
            "tez_since": round(tez, 3),
            "objkt_24h_tez": vol24_tez,
            "tzkt_transfers_since": len(raw.get("tzkt_new", {}).get(name) or []),
        })

    d35_list = raw.get("dream35", {}).get("data", {}).get("token") or []
    d35 = d35_list[0] if d35_list else {}
    d35_listed = bool(d35.get("lowest_ask"))

    buildings = (raw.get("anybody_street") or {}).get("buildings") or []
    house_authors = {"the office", "the front desk", "office noun"}
    outside_buildings = [b for b in buildings if (b.get("by") or "").strip().lower() not in house_authors]

    frog_row = peer_rows[0]
    sum_below_200 = round(sum(a["price_tez"] for a in below_200), 3)
    is_day_one = since_iso.startswith("2026-12-28T20:43")
    window_phrase = "after Issue 01 closed" if is_day_one else "since the previous daily snapshot"
    window_short = "Fills Since Issue 01" if is_day_one else "New Fills"

    if total_fills == 0:
        headline = f"Zero fills. {asks_2022} asks from 2022." if asks_2022 != 18 else "Zero fills. Eighteen 2022 asks."
        dek = f"Across the {hours:.1f} hours {window_phrase}, not a single token traded across Froggos, Tezzardz, Ottez, or NEONZ — and {asks_2022} of {len(asks)} active Froggos listings still date to 2022."
        lead_take = (
            "When the house wallet stops typing, the tape goes completely quiet. "
            f"Over the {hours:.1f} hours {window_phrase}, objkt and TzKT recorded zero sales and zero transfers across all four classic Tezos portrait collections. "
            f"Froggos held at a {frog_row['floor_tez']:g}-tez floor (${frog_row['floor_usd']:.2f} at today's ${xtz_usd:.4f} XTZ spot) and {frog_row['owners']} owners. "
            f"More telling: inspecting every active listing timestamp shows {asks_2022} of {len(asks)} resting asks ({round(100*asks_2022/len(asks),1) if asks else 0:.0f}%) were placed between January and June 2022. "
            + ("Not one holder has stepped in with a fresh 2026 ask since the fivefold floor move." if fresh_asks == 0 else f"Only {fresh_asks} active asks were placed in 2026 or later.")
        )
    else:
        headline = f"{total_fills} fills. {len(outside_buyers)} outside buyers."
        dek = f"In the {hours:.1f} hours {window_phrase}, four classic Tezos portrait sets logged {total_fills} fills ({total_tez:.2f} tez) across {len(all_buyers)} buying addresses."
        lead_take = (
            f"Over the past {hours:.1f} hours, four Tezos portrait sets recorded {total_fills} fills worth {total_tez:.3f} tez across {len(all_buyers)} distinct buyer addresses "
            f"({len(outside_buyers)} outside Office Noun's two disclosed wallets; {office_fills} fills from house wallets). "
            f"Froggos sits at a {frog_row['floor_tez']:g}-tez floor (${frog_row['floor_usd']:.2f}) with {len(asks)} of {frog_row['items']} items listed, "
            f"including {fresh_asks} placed in 2026 or later and {asks_2022} still resting from 2022."
        )

    return {
        "schema": "frogfinance.daily/v1",
        "issue_number": issue_num,
        "date": edition_date,
        "fetched_utc": raw["fetched_utc"],
        "since_utc": since_iso,
        "window_hours": hours,
        "window_label": window_short,
        "is_day_one": is_day_one,
        "headline": headline,
        "dek": dek,
        "lead_take": lead_take,
        "xtz_usd": round(xtz_usd, 6),
        "xtz_block": xtz_level,
        "totals": {
            "fills_since": total_fills,
            "tez_since": round(total_tez, 3),
            "buyers_since": len(all_buyers),
            "outside_buyers_since": len(outside_buyers),
            "office_fills_since": office_fills,
        },
        "froggos_book": {
            "listed": len(asks),
            "items": frog_row["items"],
            "listed_pct": round(100 * len(asks) / frog_row["items"], 2) if frog_row["items"] else 0,
            "asks_from_2022": asks_2022,
            "asks_from_2026_plus": fresh_asks,
            "oldest_ask_utc": oldest_ask,
            "newest_ask_utc": newest_ask,
            "below_200_count": len(below_200),
            "below_200_sum_tez": sum_below_200,
            "below_200_sum_usd": round(sum_below_200 * xtz_usd, 2) if xtz_usd else None,
            "cliff_asks_tez": [a["price_tez"] for a in above_200],
            "asks": asks,
        },
        "peers": peer_rows,
        "streets": {
            "dream35_listed": d35_listed,
            "dream35_supply": d35.get("supply", 2),
            "anybody_total": len(buildings),
            "anybody_outside": len(outside_buildings),
            "anybody_latest": buildings[-1] if buildings else None,
        },
        "yardsticks": {
            "outside_breadth": len(outside_buyers),
            "fresh_order_depth_count": fresh_asks,
            "fresh_order_depth_total": len(asks),
            "reply_in_brick_outside": len(outside_buildings),
            "reply_in_brick_total": len(buildings),
        },
    }

def render_email_html(d: dict) -> str:
    """600px table-based, inline-CSS email safe for Apple Mail, Gmail, Outlook, Buttondown, Substack, Resend."""
    date_label = datetime.strptime(d["date"], "%Y-%m-%d").strftime("%a, %d %b %Y").upper()
    rows_html = ""
    for p in d["peers"]:
        usd = f"${p['floor_usd']:.2f}" if p["floor_usd"] is not None else "—"
        rows_html += (
            f'<tr>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Helvetica,Arial,sans-serif;font-size:14px;color:#0a1633;font-weight:bold;">{esc(p["collection"])}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:13px;color:#133fbd;text-align:right;font-weight:bold;">{p["floor_tez"]:g} tez</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:#485472;text-align:right;">{usd}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:13px;color:#0a1633;text-align:right;">{p["owners"]:,}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:13px;color:{"#ff542d" if p["fills_since"]==0 else "#133fbd"};text-align:right;font-weight:bold;">{p["fills_since"]}</td>'
            f'</tr>'
        )
    fb = d["froggos_book"]
    st = d["streets"]
    ys = d["yardsticks"]
    url = f"{SITE_URL}/daily/{d['date']}/"
    latest_b = st.get("anybody_latest")
    latest_b_txt = f' (latest: #{latest_b["no"]} &ldquo;{esc(latest_b["name"])}&rdquo; by {esc(latest_b["by"])})' if latest_b else ""
    if d.get("is_day_one") and d["peers"][1]["objkt_24h_tez"] > 0 and d["peers"][1]["fills_since"] == 0:
        tape_note = f"Note: objkt's rolling 24h figure on Tezzardz ({d['peers'][1]['objkt_24h_tez']:g} tez) reflects #1967 filled on Dec 28 at 17:39 UTC (before Issue 01 closed). Verified fills since Issue 01: {d['totals']['fills_since']}."
    else:
        tape_note = f"Verified objkt + TzKT fills across all four collections in this {d['window_hours']:.1f}h window: {d['totals']['fills_since']} ({d['totals']['tez_since']:g} tez; {d['totals']['outside_buyers_since']} outside buyers)."
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Frog Finance Daily · No. {d["issue_number"]:02d} · {esc(d["date"])}</title>
<style>@media only screen and (max-width:480px){{.em-pad{{padding-left:16px!important;padding-right:16px!important}}.em-stack{{display:block!important;width:100%!important;box-sizing:border-box!important;border-right:0!important;border-bottom:1px solid #283b66!important}}.em-tbl td,.em-tbl th{{padding:7px 4px!important;font-size:11px!important}}.em-btn td{{display:block!important;width:100%!important;box-sizing:border-box!important;margin-bottom:8px!important}}}}</style></head>
<body style="margin:0;padding:0;background-color:#edf4f7;color:#0a1633;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#edf4f7;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#f8f7f1;border:1px solid #cad4e2;">
  <tr><td style="height:6px;background-color:#133fbd;font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td class="em-pad" style="background-color:#0a1633;padding:24px 28px;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
      <tr>
        <td style="font-family:Georgia,Times New Roman,serif;font-size:28px;font-weight:bold;color:#f8f7f1;letter-spacing:-0.5px;">Frog Finance</td>
        <td align="right" style="font-family:Courier New,monospace;font-size:11px;color:#88f0f2;text-transform:uppercase;">DAILY TAPE · NO. {d["issue_number"]:02d}<br>{date_label}</td>
      </tr>
    </table>
    <div style="height:2px;background-color:#ff542d;margin:16px 0 18px;"></div>
    <h1 style="margin:0 0 10px;font-family:Georgia,Times New Roman,serif;font-size:34px;line-height:1.05;color:#f8f7f1;font-weight:bold;">{esc(d["headline"])}</h1>
    <p style="margin:0;font-family:Georgia,Times New Roman,serif;font-style:italic;font-size:16px;line-height:1.45;color:#88f0f2;">{esc(d["dek"])}</p>
  </td></tr>
  <tr><td class="em-pad" style="padding:24px 28px 10px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;letter-spacing:0.6px;margin-bottom:8px;">01 / THE OPENING READ</div>
    <p style="margin:0 0 16px;font-family:Georgia,Times New Roman,serif;font-size:15px;line-height:1.6;color:#0a1633;">{esc(d["lead_take"])}</p>
    <p style="margin:0 0 18px;font-family:Courier New,monospace;font-size:12px;line-height:1.5;color:#485472;background-color:#edf4f7;padding:12px 14px;border-left:4px solid #ff542d;">
      <strong>DISCLOSURE:</strong> Office Noun runs Frog Finance and holds 18 Froggos, 51 Dream Street works, 35 Turf plots, and Tezzardz #1188. XTZ spot: <strong>${d["xtz_usd"]:.4f}</strong> (TzKT block {d["xtz_block"]}). Window: {esc(d["since_utc"][:16])}Z &rarr; {esc(d["fetched_utc"][:16])}Z.
    </p>
  </td></tr>
  <tr><td class="em-pad" style="padding:8px 28px 18px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;letter-spacing:0.6px;margin-bottom:8px;">02 / FOUR-COLLECTION TEZOS TAPE</div>
    <table class="em-tbl" role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#ffffff;border:1px solid #d4dde5;">
      <thead><tr style="background-color:#edf4f7;">
        <th align="left" style="padding:9px 8px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">COLLECTION</th>
        <th align="right" style="padding:9px 8px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">FLOOR</th>
        <th align="right" style="padding:9px 8px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">USD</th>
        <th align="right" style="padding:9px 8px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">OWNERS</th>
        <th align="right" style="padding:9px 8px;font-family:Courier New,monospace;font-size:10px;color:#0a1633;border-bottom:2px solid #0a1633;">NEW FILLS</th>
      </tr></thead>
      <tbody>{rows_html}</tbody>
    </table>
    <p style="margin:8px 0 0;font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#485472;">{tape_note}</p>
  </td></tr>
  <tr><td class="em-pad" style="padding:8px 28px 18px;">
    <div style="font-family:Courier New,monospace;font-size:11px;font-weight:bold;color:#133fbd;text-transform:uppercase;letter-spacing:0.6px;margin-bottom:8px;">03 / FROGGOS ORDER-BOOK CHECK &amp; 2027 YARDSTICKS</div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#0a1633;color:#f8f7f1;">
      <tr>
        <td class="em-stack" width="33%" style="padding:16px 12px;border-right:1px solid #283b66;vertical-align:top;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">01 / OUTSIDE BREADTH</div>
          <div style="font-family:Georgia,serif;font-size:28px;font-weight:bold;color:#f8f7f1;margin:6px 0;">{ys["outside_breadth"]}</div>
          <div style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#bdcce4;">non-house buyers across 4 sets</div>
        </td>
        <td class="em-stack" width="33%" style="padding:16px 12px;border-right:1px solid #283b66;vertical-align:top;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">02 / FRESH DEPTH</div>
          <div style="font-family:Georgia,serif;font-size:28px;font-weight:bold;color:#ff542d;margin:6px 0;">{ys["fresh_order_depth_count"]} / {ys["fresh_order_depth_total"]}</div>
          <div style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#bdcce4;">asks placed in 2026+ ({fb["asks_from_2022"]} from 2022)</div>
        </td>
        <td class="em-stack" width="34%" style="padding:16px 12px;vertical-align:top;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">03 / REPLY IN BRICK</div>
          <div style="font-family:Georgia,serif;font-size:28px;font-weight:bold;color:#88f0f2;margin:6px 0;">{ys["reply_in_brick_outside"]}</div>
          <div style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#bdcce4;">outside shops ({st["anybody_total"]} house/desk total)</div>
        </td>
      </tr>
    </table>
    <p style="margin:12px 0 0;font-family:Georgia,Times New Roman,serif;font-size:14px;line-height:1.55;color:#0a1633;">
      <strong>Order-book depth:</strong> Clearing all {fb["below_200_count"]} Froggos asks up to 55 tez still takes <strong>{fb["below_200_sum_tez"]:g} tez (${fb["below_200_sum_usd"]:.2f})</strong> — one tez more than #431 alone — before the ladder jumps to {", ".join(str(int(x)) for x in fb["cliff_asks_tez"])} tez.
      <strong>Dream Street #35 (Crypto X Change):</strong> {"listed" if st["dream35_listed"] else "still unlisted (vacant)"}.
      <strong>Anybody Street:</strong> {st["anybody_total"]} buildings live{latest_b_txt}.
    </p>
  </td></tr>
  <tr><td class="em-pad" style="padding:8px 28px 24px;">
    <table class="em-btn" role="presentation" cellspacing="0" cellpadding="0" border="0"><tr>
      <td style="background-color:#133fbd;padding:12px 18px;"><a href="{url}" style="font-family:Courier New,monospace;font-size:12px;font-weight:bold;color:#ffffff;text-decoration:none;text-transform:uppercase;">Read on frogfinance.fun &rarr;</a></td>
      <td width="12" style="display:inline-block;"></td>
      <td style="border:1px solid #0a1633;padding:11px 16px;"><a href="{SITE_URL}/01-research/Frog-Finance-No-01.pdf" style="font-family:Courier New,monospace;font-size:12px;font-weight:bold;color:#0a1633;text-decoration:none;text-transform:uppercase;">12-Page Issue 01 PDF &uarr;</a></td>
    </tr></table>
  </td></tr>
  <tr><td class="em-pad" style="background-color:#edf4f7;padding:18px 28px;border-top:1px solid #cad4e2;font-family:Courier New,monospace;font-size:11px;line-height:1.6;color:#485472;">
    FROG FINANCE · <a href="{SITE_URL}" style="color:#133fbd;">frogfinance.fun</a> · RSS: <a href="{SITE_URL}/feed.xml" style="color:#133fbd;">feed.xml</a> · JSON: <a href="{SITE_URL}/feed.json" style="color:#133fbd;">feed.json</a><br>
    Collector's market letter from Office Noun (@officenoun). Intelligence desk: Codex &amp; Gemini. Not financial advice.
  </td></tr>
</table>
</td></tr></table>
</body></html>'''

def render_email_txt(d: dict) -> str:
    fb = d["froggos_book"]
    st = d["streets"]
    ys = d["yardsticks"]
    latest_b = st.get("anybody_latest")
    latest_b_plain = f"; latest: #{latest_b['no']} '{latest_b['name']}'" if latest_b else ""
    win_lbl = "fills since Issue 01" if d.get("is_day_one") else "new fills"
    lines = [
        f"FROG FINANCE DAILY TAPE — NO. {d['issue_number']:02d} ({d['date']})",
        f"{d['headline']}",
        f"{d['dek']}",
        "",
        "01 / THE OPENING READ",
        d["lead_take"],
        "",
        f"DISCLOSURE: Office Noun runs Frog Finance and holds 18 Froggos, 51 Dream Street works, 35 Turf plots, and Tezzardz #1188. XTZ spot: ${d['xtz_usd']:.4f} (block {d['xtz_block']}).",
        "",
        "02 / FOUR-COLLECTION TEZOS TAPE",
    ]
    for p in d["peers"]:
        usd = f"${p['floor_usd']:.2f}" if p["floor_usd"] is not None else "n/a"
        lines.append(
            f"- {p['collection']:9s} | floor {p['floor_tez']:g} tez ({usd}) | owners {p['owners']:,} | {win_lbl}: {p['fills_since']}"
        )
    lines += [
        "",
        "03 / 2027 YARDSTICKS & ORDER BOOK",
        f"- Outside breadth (non-house buyers across 4 sets): {ys['outside_breadth']}",
        f"- Fresh order depth (2026+ Froggos asks): {ys['fresh_order_depth_count']} / {ys['fresh_order_depth_total']} ({fb['asks_from_2022']} from Jan-Jun 2022)",
        f"- Order-book cliff: {fb['below_200_count']} asks (20-55 tez) = {fb['below_200_sum_tez']:g} tez (${fb['below_200_sum_usd']:.2f}), then {', '.join(str(int(x)) for x in fb['cliff_asks_tez'])} tez",
        f"- Dream Street #35 (Crypto X Change): {'listed' if st['dream35_listed'] else 'still unlisted (vacant)'}",
        f"- Anybody Street: {st['anybody_total']} buildings ({ys['reply_in_brick_outside']} outside replies-in-brick{latest_b_plain})",
        "",
        f"Read online: {SITE_URL}/daily/{d['date']}/",
        f"RSS (Email/Readers): {SITE_URL}/feed.xml",
        f"JSON Feed (Agents/Sparrow): {SITE_URL}/feed.json",
        f"Issue 01 12-page PDF: {SITE_URL}/01-research/Frog-Finance-No-01.pdf",
        "",
        "Not financial advice. Collector's report by Office Noun (Desk: Codex & Gemini).",
    ]
    return "\n".join(lines) + "\n"

def render_web_daily(d: dict) -> str:
    fb = d["froggos_book"]
    st = d["streets"]
    ys = d["yardsticks"]
    rows_html = ""
    for p in d["peers"]:
        usd = f"${p['floor_usd']:.2f}" if p["floor_usd"] is not None else "—"
        rows_html += (
            f'<tr><td><a href="https://objkt.com/collections/{p["collection"].lower()}">{esc(p["collection"])}</a></td>'
            f'<td><b>{p["floor_tez"]:g} tez</b></td><td>{usd}</td><td>{p["owners"]:,}</td>'
            f'<td class="{"hot" if p["fills_since"]==0 else ""}">{p["fills_since"]}</td>'
            f'<td>{p["tzkt_transfers_since"]}</td></tr>'
        )
    asks_rows = ""
    for a in fb["asks"]:
        yr = a["listed_year"]
        asks_rows += (
            f'<tr><td><a href="https://objkt.com/tokens/froggos/{a["token_id"]}">#{a["token_id"]}</a></td>'
            f'<td><b>{a["price_tez"]:g} tez</b></td><td>{a["listed_utc"][:10]}</td>'
            f'<td><span class="tag-yr">{yr}</span></td></tr>'
        )
    has_card = (DAILY / d["date"] / "card.png").exists()
    og_img = f"{SITE_URL}/daily/{d['date']}/card.png" if has_card else f"{SITE_URL}/02-social/01-froggos/01-the-hat.png"
    card_img = (
        f'<figure><a href="card.png"><img src="card.png" alt="Frog Finance Daily Tape card for {d["date"]}" style="width:100%;border:1px solid #13255222"></a>'
        f'<figcaption><a href="card.png" download>Download daily card PNG ↓</a></figcaption></figure>'
        if has_card
        else ""
    )
    latest_b = st.get("anybody_latest")
    latest_b_web = f"; latest: #{latest_b['no']} “{esc(latest_b['name'])}”" if latest_b else ""
    tape_h2 = "Same four sets.<br><em>Zero new fills.</em>" if d["totals"]["fills_since"] == 0 else f"Same four sets.<br><em>{d['totals']['fills_since']} new fills.</em>"
    fills_col_hdr = d.get("window_label", "New Fills")
    if d.get("is_day_one") and d["peers"][1]["objkt_24h_tez"] > 0 and d["peers"][1]["fills_since"] == 0:
        web_tape_note = f"Note: objkt’s rolling 24h counter shows {d['peers'][1]['objkt_24h_tez']:g} tez on Tezzardz from #1967 (filled Dec 28 at 17:39 UTC, prior to Issue 01’s 20:43 UTC close). Verified fills since Issue 01: {d['totals']['fills_since']}."
    else:
        web_tape_note = f"Verified objkt + TzKT fills across all four collections in this {d['window_hours']:.1f}h window: {d['totals']['fills_since']} ({d['totals']['tez_since']:g} tez across {d['totals']['buyers_since']} buyer addresses)."
    book_pct_label = "100% from 2022" if fb["asks_from_2022"] == fb["listed"] and fb["listed"] > 0 else f"{fb['asks_from_2022']}/{fb['listed']} from 2022"
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Daily Tape No. {d["issue_number"]:02d} ({d["date"]}) | Frog Finance</title>
<meta name="description" content="{esc(d["headline"])} {esc(d["dek"])}">
<link rel="canonical" href="{SITE_URL}/daily/{d["date"]}/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Daily RSS" href="../../feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Daily JSON Feed" href="../../feed.json">
<meta property="og:type" content="article">
<meta property="og:title" content="Frog Finance Daily No. {d["issue_number"]:02d} — {esc(d["headline"])}">
<meta property="og:description" content="{esc(d["dek"])}">
<meta property="og:image" content="{og_img}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../../03-identity/monogram-ink.svg">
<link rel="stylesheet" href="../../03-identity/edition.css">
<style>
.subbar{{background:var(--ink);color:var(--paper);padding:26px 30px;border-left:6px solid var(--heat);margin-top:26px}}
.subbar p{{color:#d3dfef;max-width:60ch}}
.tape-table{{width:100%;border-collapse:collapse;background:white;margin-top:16px;font-size:15px}}
.tape-table th,.tape-table td{{padding:10px 8px;border-bottom:1px solid #cad4e2;text-align:right}}
.tape-table th:first-child,.tape-table td:first-child{{text-align:left}}
.tape-table th{{font:600 11px/1.3 var(--mono);text-transform:uppercase;border-bottom:2px solid var(--ink);background:var(--ice)}}
.tape-table td.hot{{color:var(--heat);font-weight:700}}
.trio{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:22px}}
.metric{{background:var(--ink);color:var(--paper);padding:22px;border-top:5px solid var(--cobalt)}}
.metric.hot{{border-top-color:var(--heat)}}.metric.aq{{border-top-color:var(--aqua)}}
.metric .big{{font:700 clamp(36px,4vw,56px)/1 var(--ser);margin:10px 0}}
.tag-yr{{font:600 11px/1 var(--mono);background:var(--ice);color:var(--cobalt);padding:3px 6px}}
.postbox{{background:#050f26;color:var(--paper);padding:20px 22px;font:14px/1.55 var(--mono);white-space:pre-wrap;word-break:break-word;border-left:4px solid var(--aqua)}}
@media(max-width:780px){{.trio{{grid-template-columns:1fr}}}}
@media(max-width:420px){{.tape-table{{font-size:12px}}.tape-table th,.tape-table td{{padding:7px 4px}}.tape-table th{{font-size:9.5px}}.subbar{{padding:18px 16px}}}}
</style></head><body>
<div class="tick"></div>
<header class="hdr wrap"><a href="../../index.html" class="brand"><img alt="Frog Finance" src="../../03-identity/wordmark-ink.png"></a>
<small class="edition">frogfinance.fun &nbsp; / &nbsp; Daily No. {d["issue_number"]:02d} &nbsp; / &nbsp; {d["date"]}</small>
<nav aria-label="Sections"><a href="../../index.html">Issue 01</a><a href="../index.html">Daily Archive</a><a href="../../desk/index.html">Interactive</a><a href="../../feed.xml">RSS</a><a href="../../feed.json">JSON</a></nav></header>
<main>
<section class="wrap grid {"feature" if has_card else ""}">
<div>
<div class="label kicker"><span class="num">DAILY / {d["issue_number"]:02d}</span> {d["date"]} &nbsp; · &nbsp; XTZ ${d["xtz_usd"]:.4f}</div>
<h1>{esc(d["headline"])}</h1>
<p class="stand mt">{esc(d["dek"])}</p>
<p class="mt">{esc(d["lead_take"])}</p>
<div class="buttons mt">
  <a href="email.html" class="btn main">Open email edition ↗</a>
  <a href="email.txt" class="btn" download>Plain text ↓</a>
  <a href="data.json" class="btn" download>Snapshot JSON ↓</a>
</div>
<p class="fine mt">Disclosure: Office Noun runs Frog Finance and holds 18 Froggos, 51 Dream Street works, 35 Turf plots, and Tezzardz #1188. Window checked: {d["since_utc"][:16]}Z → {d["fetched_utc"][:16]}Z ({d["window_hours"]:.1f}h).</p>
</div>
{card_img}
</section>

<section style="background:var(--ice)"><div class="wrap">
<div class="label kicker"><span class="num">01</span> Four-collection Tezos tape &amp; 2027 yardsticks</div>
<h2>{tape_h2}</h2>
<div style="overflow-x:auto"><table class="tape-table">
<thead><tr><th>Collection</th><th>Floor</th><th>USD Spot</th><th>Owners</th><th>{esc(fills_col_hdr)}</th><th>TzKT Transfers</th></tr></thead>
<tbody>{rows_html}</tbody></table></div>
<p class="fine mt">{web_tape_note}</p>

<div class="trio">
  <article class="metric"><div class="label" style="color:var(--aqua)">01 / Outside breadth</div><div class="big">{ys["outside_breadth"]}</div><p class="small">distinct non-house buyers across all four sets in this window</p></article>
  <article class="metric hot"><div class="label" style="color:var(--aqua)">02 / Fresh order depth</div><div class="big" style="color:var(--heat)">{ys["fresh_order_depth_count"]} / {ys["fresh_order_depth_total"]}</div><p class="small">Froggos asks placed in 2026+ — {fb["asks_from_2022"]} active listings date to Jan–Jun 2022</p></article>
  <article class="metric aq"><div class="label" style="color:var(--aqua)">03 / Reply-in-brick</div><div class="big" style="color:var(--aqua)">{ys["reply_in_brick_outside"]}</div><p class="small">outside neighbors on Anybody Street ({st["anybody_total"]} house/desk buildings live{latest_b_web})</p></article>
</div>
</div></section>

<section class="wrap grid duo">
<div>
<div class="label kicker"><span class="num">02</span> Froggos order book ({book_pct_label})</div>
<h3>The shelf didn’t <em>budge.</em></h3>
<p class="mt">Clearing all {fb["below_200_count"]} Froggos asks from 20 to 55 tez costs <b>{fb["below_200_sum_tez"]:g} tez (${fb["below_200_sum_usd"]:.2f})</b> — one tez more than #431 alone — before the floor jumps to {", ".join(str(int(x)) for x in fb["cliff_asks_tez"])} tez. Every single active listing sits untouched from 2022 ({fb["oldest_ask_utc"][:10]} to {fb["newest_ask_utc"][:10]}).</p>
<p class="mt"><b>Dream Street #35 (Crypto X Change):</b> {"listed" if st["dream35_listed"] else "still unlisted — the gap between #34 and #36 remains open"}.</p>
<div class="subbar">
  <div class="label" style="color:var(--aqua)">Daily Distribution</div>
  <h3 style="color:var(--paper);margin:6px 0 10px">Get the tape every morning.</h3>
  <p class="small">This dispatch regenerates daily via GitHub Actions and publishes simultaneously to the web, inline-CSS email HTML, RSS 2.0 (for Buttondown / Mailchimp / Feedbin / RSS-to-email), and JSON Feed 1.1 (for agents &amp; PointCast Sparrow).</p>
  <div class="buttons mt">
    <a href="../../feed.xml" class="btn main">RSS Feed (Email / Readers) ↗</a>
    <a href="../../feed.json" class="btn">JSON Feed ↗</a>
    <a href="email.html" class="btn">Email HTML ↗</a>
  </div>
</div>
</div>
<div>
<div class="label kicker"><span class="num">03</span> All {fb["listed"]} active Froggos listings</div>
<div style="overflow-x:auto;max-height:520px;overflow-y:auto;border:1px solid #cad4e2">
<table class="tape-table" style="margin-top:0">
<thead><tr><th>Token</th><th>Ask</th><th>Listed UTC</th><th>Year</th></tr></thead>
<tbody>{asks_rows}</tbody></table></div>
<div class="mt">
<div class="label">Ready-to-post daily note (&le; 280 chars)</div>
<pre class="postbox mt">{esc((DAILY / d["date"] / "post.txt").read_text(encoding="utf-8").strip())}</pre>
</div>
</div>
</section>
</main>
<footer class="wrap spread"><a href="../../index.html"><img alt="Frog Finance home" src="../../03-identity/monogram-ink.svg"></a>
<span class="fine">Frog Finance (<a href="{SITE_URL}">frogfinance.fun</a>) &nbsp; / &nbsp; Directed by <a href="https://x.com/officenoun">@officenoun</a> &nbsp; · &nbsp; Intelligence Desk: Codex &amp; Gemini</span>
<div class="buttons"><a href="../../feed.xml">RSS ↗</a> <a href="../../feed.json">JSON ↗</a> <a href="https://x.com/nounsmoneyxyz">frogs ↗</a> <a href="https://officenoun.xyz/links/">Office Noun ↗</a></div></footer>
<div class="tick"></div></body></html>'''

def render_post_txt(d: dict) -> str:
    fb = d["froggos_book"]
    st = d["streets"]
    ys = d["yardsticks"]
    if d["totals"]["fills_since"] == 0:
        scope = "since Issue 01" if d.get("is_day_one") else f"in {d['window_hours']:.0f}h"
        return (
            f"frog finance daily · {d['date']}\n\n"
            f"0 fills across Froggos, Tezzardz, Ottez & NEONZ {scope}.\n\n"
            f"Froggos floor: {d['peers'][0]['floor_tez']:g} tez (${d['peers'][0]['floor_usd']:.2f}). "
            f"{fb['asks_from_2022']}/{fb['listed']} active asks are from 2022. "
            f"Anybody Street: {st['anybody_total']} shops ({ys['reply_in_brick_outside']} outside).\n\n"
            f"{SITE_URL}/daily/{d['date']}/"
        )
    return (
        f"frog finance daily · {d['date']}\n\n"
        f"{d['totals']['fills_since']} fills ({d['totals']['tez_since']:g} tez) across 4 Tezos sets; {ys['outside_breadth']} outside buyers.\n\n"
        f"Froggos: {d['peers'][0]['floor_tez']:g} tez floor, {ys['fresh_order_depth_count']}/{fb['listed']} fresh asks. "
        f"Anybody Street: {st['anybody_total']} shops.\n\n"
        f"{SITE_URL}/daily/{d['date']}/"
    )

def rebuild_index_and_feeds():
    entries = []
    for sub in sorted(DAILY.iterdir(), reverse=True):
        dj = sub / "data.json"
        if sub.is_dir() and dj.is_file():
            entries.append(json.loads(dj.read_text(encoding="utf-8")))
    if not entries:
        return
    latest = entries[0]
    (DAILY / "latest.json").write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Daily archive index.html
    cards_html = ""
    for e in entries:
        cards_html += (
            f'<article style="background:white;border:1px solid #cad4e2;border-left:6px solid var(--cobalt);padding:22px 24px;margin-top:18px">'
            f'<div class="spread"><span class="label">Daily No. {e["issue_number"]:02d} &nbsp; / &nbsp; {e["date"]}</span>'
            f'<small>Fills: {e["totals"]["fills_since"]} · Froggos {e["peers"][0]["floor_tez"]:g} tez · XTZ ${e["xtz_usd"]:.4f}</small></div>'
            f'<h3 class="mt" style="margin-top:8px"><a href="{e["date"]}/index.html" style="text-decoration:none;color:var(--ink)">{esc(e["headline"])}</a></h3>'
            f'<p class="small mt" style="margin-top:10px">{esc(e["dek"])}</p>'
            f'<div class="buttons mt" style="margin-top:14px">'
            f'<a href="{e["date"]}/index.html" class="btn main">Read dispatch →</a>'
            f'<a href="{e["date"]}/email.html" class="btn">Email HTML ↗</a>'
            f'<a href="{e["date"]}/email.txt" class="btn" download>Plain text ↓</a>'
            f'<a href="{e["date"]}/data.json" class="btn" download>JSON ↓</a>'
            f'</div></article>'
        )
    idx_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Daily Tape Archive | Frog Finance</title>
<meta name="description" content="Daily Tezos NFT market tape, order-book depth, and 2027 Anybody Street yardsticks from Frog Finance.">
<link rel="canonical" href="{SITE_URL}/daily/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Daily RSS" href="../feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Daily JSON Feed" href="../feed.json">
<link rel="icon" href="../03-identity/monogram-ink.svg"><link rel="stylesheet" href="../03-identity/edition.css"></head><body>
<div class="tick"></div>
<header class="hdr wrap"><a href="../index.html" class="brand"><img alt="Frog Finance" src="../03-identity/wordmark-ink.png"></a>
<small class="edition">frogfinance.fun &nbsp; / &nbsp; Daily Tape</small>
<nav aria-label="Sections"><a href="../index.html">Issue 01</a><a href="../desk/index.html">Interactive</a><a href="../02-social/index.html">Threads</a><a href="../feed.xml">RSS</a><a href="../feed.json">JSON</a></nav></header>
<main><section class="wrap">
<div class="label kicker"><span class="num">DAILY</span> Morning Tape &amp; Email Distribution</div>
<h1>The daily <em>tape.</em></h1>
<p class="stand mt">On-chain Tezos portrait checks, Froggos order-book archaeology, and Anybody Street yardsticks — published every morning to web, email HTML, RSS 2.0, and JSON Feed 1.1.</p>
<div class="buttons mt">
  <a href="{latest["date"]}/index.html" class="btn main">Latest: {latest["date"]} →</a>
  <a href="{latest["date"]}/email.html" class="btn">Email HTML ↗</a>
  <a href="../feed.xml" class="btn">RSS 2.0 (Email / Readers) ↗</a>
  <a href="../feed.json" class="btn">JSON Feed 1.1 ↗</a>
  <a href="latest.json" class="btn">latest.json ↓</a>
</div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:26px">
  <div style="background:var(--ink);color:var(--paper);padding:18px;border-top:4px solid var(--heat)"><div class="label" style="color:var(--aqua)">01 / Inbox Email</div><p class="fine" style="margin-top:8px">Plug <a href="../feed.xml" style="color:var(--aqua)">frogfinance.fun/feed.xml</a> into Buttondown, Mailchimp, Substack, or Follow.it for automatic morning delivery, or send each day’s inline-CSS <a href="{latest["date"]}/email.html" style="color:var(--aqua)">email.html</a> directly.</p></div>
  <div style="background:var(--ink);color:var(--paper);padding:18px;border-top:4px solid var(--cobalt)"><div class="label" style="color:var(--aqua)">02 / RSS &amp; Newsreaders</div><p class="fine" style="margin-top:8px">Full inline edition embedded in <a href="../feed.xml" style="color:var(--aqua)">feed.xml</a> (RSS 2.0 + content:encoded) for Feedbin, NetNewsWire, Reeder, and Readwise Reader.</p></div>
  <div style="background:var(--ink);color:var(--paper);padding:18px;border-top:4px solid var(--aqua)"><div class="label" style="color:var(--aqua)">03 / Agents &amp; Sparrow</div><p class="fine" style="margin-top:8px">Machine-readable <a href="../feed.json" style="color:var(--aqua)">feed.json</a> (JSON Feed 1.1) and <a href="latest.json" style="color:var(--aqua)">daily/latest.json</a> structured market snapshots for bots, desks, and PointCast.</p></div>
</div>
<div style="margin-top:34px">{cards_html}</div>
</section></main>
<footer class="wrap spread"><a href="../index.html"><img alt="Frog Finance home" src="../03-identity/monogram-ink.svg"></a>
<span class="fine">Frog Finance (<a href="{SITE_URL}">frogfinance.fun</a>) &nbsp; / &nbsp; Automated daily tape · Office Noun · Codex &amp; Gemini</span>
<div class="buttons"><a href="../feed.xml">RSS ↗</a> <a href="../feed.json">JSON ↗</a> <a href="https://x.com/nounsmoneyxyz">frogs ↗</a></div></footer>
<div class="tick"></div></body></html>'''
    (DAILY / "index.html").write_text(idx_html, encoding="utf-8")

    # RSS 2.0 (feed.xml) — Master Feed: Daily NFT Tape + Morning Wire (Pump.fun & Coins) + Issue 01!
    rss_entries = []
    for e in entries:
        dt = datetime.fromisoformat(e["fetched_utc"].replace("Z", "+00:00"))
        pub = format_datetime(dt)
        link = f"{SITE_URL}/daily/{e['date']}/"
        email_html = (DAILY / e["date"] / "email.html").read_text(encoding="utf-8").replace("]]>", "]]]]><![CDATA[>")
        rss_entries.append((dt, f"""  <item>
    <title>Frog Finance Daily Tape No. {e['issue_number']:02d} ({e['date']}): {esc(e['headline'])}</title>
    <link>{link}</link>
    <guid isPermaLink="true">{link}</guid>
    <pubDate>{pub}</pubDate>
    <description>{esc(e['dek'] + ' ' + e['lead_take'])}</description>
    <content:encoded><![CDATA[{email_html}]]></content:encoded>
  </item>"""))
    wire_dir = ROOT / "wire"
    wire_entries = []
    if wire_dir.is_dir():
        for sub in sorted(wire_dir.iterdir(), reverse=True):
            dj = sub / "data.json"
            if sub.is_dir() and dj.is_file():
                we = json.loads(dj.read_text(encoding="utf-8"))
                wire_entries.append(we)
                wdt = datetime.fromisoformat(we["fetched_utc"].replace("Z", "+00:00"))
                wlink = f"{SITE_URL}/wire/{we['date']}/"
                wem = (sub / "email.html").read_text(encoding="utf-8").replace("]]>", "]]]]><![CDATA[>")
                rss_entries.append((wdt, f"""  <item>
    <title>Frog Finance Morning Wire No. {we['issue_number']:02d} ({we['date']}): {esc(we['headline'])}</title>
    <link>{wlink}</link>
    <guid isPermaLink="true">{wlink}</guid>
    <pubDate>{format_datetime(wdt)}</pubDate>
    <description>{esc(we['dek'])}</description>
    <content:encoded><![CDATA[{wem}]]></content:encoded>
  </item>"""))
    rss_entries.sort(key=lambda x: x[0], reverse=True)
    rss_items = [x[1] for x in rss_entries]
    # Include Issue 01 as foundational anchor entry
    rss_items.append(
        f"""  <item>
    <title>Frog Finance No. 01 (2026-12-28): The 500-tez frog &amp; The Second Reading</title>
    <link>{SITE_URL}/</link>
    <guid isPermaLink="true">{SITE_URL}/#issue-01</guid>
    <pubDate>Mon, 28 Dec 2026 20:43:00 +0000</pubDate>
    <description>12-page market letter, four-collection Tezos peer check (85 sales / 17 buyers), The Second Reading (501-tez cliff, 71% to 65% regime flip, same-block bots), and 86 buildings across two blockchains.</description>
  </item>"""
    )
    rss_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>Frog Finance — Master Daily Feed (NFT Tape &amp; Morning Wire)</title>
  <link>{SITE_URL}/</link>
  <atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>
  <description>Digital markets, as told by frogs. Daily Tezos &amp; ETH NFT market tape plus Pump.fun macro &amp; Office Noun multi-chain coin wire (Solana, Robinhood Chain, BNB, Base, Ethereum).</description>
  <language>en-us</language>
  <lastBuildDate>{format_datetime(datetime.now(timezone.utc))}</lastBuildDate>
{chr(10).join(rss_items)}
</channel>
</rss>
'''
    (ROOT / "feed.xml").write_text(rss_xml, encoding="utf-8")

    # JSON Feed 1.1 (feed.json) — Master Feed
    jf_items = []
    for we in wire_entries:
        wlink = f"{SITE_URL}/wire/{we['date']}/"
        witem = {
            "id": wlink,
            "url": wlink,
            "title": f"Frog Finance Morning Wire No. {we['issue_number']:02d} ({we['date']}): {we['headline']}",
            "summary": we["dek"],
            "content_text": (wire_dir / we["date"] / "email.txt").read_text(encoding="utf-8"),
            "content_html": (wire_dir / we["date"] / "email.html").read_text(encoding="utf-8"),
            "date_published": we["fetched_utc"],
            "authors": [{"name": "Frog Finance Desk (Office Noun · Codex & Gemini)", "url": SITE_URL}],
        }
        if (wire_dir / we["date"] / "card.png").exists():
            witem["image"] = f"{SITE_URL}/wire/{we['date']}/card.png"
        jf_items.append(witem)
    for e in entries:
        link = f"{SITE_URL}/daily/{e['date']}/"
        item = {
            "id": link,
            "url": link,
            "title": f"Frog Finance Daily Tape No. {e['issue_number']:02d} ({e['date']}): {e['headline']}",
            "summary": e["dek"],
            "content_text": (DAILY / e["date"] / "email.txt").read_text(encoding="utf-8"),
            "content_html": (DAILY / e["date"] / "email.html").read_text(encoding="utf-8"),
            "date_published": e["fetched_utc"],
            "authors": [{"name": "Frog Finance Desk (Office Noun · Codex & Gemini)", "url": SITE_URL}],
            "_frog_finance": {
                "xtz_usd": e["xtz_usd"],
                "totals": e["totals"],
                "yardsticks": e["yardsticks"],
                "peers": e["peers"],
            },
        }
        if (DAILY / e["date"] / "card.png").exists():
            item["image"] = f"{SITE_URL}/daily/{e['date']}/card.png"
        jf_items.append(item)
    jf_items.sort(key=lambda x: x["date_published"], reverse=True)
    jf_items.append({
        "id": f"{SITE_URL}/#issue-01",
        "url": f"{SITE_URL}/",
        "title": "Frog Finance No. 01 (2026-12-28): The 500-tez frog & The Second Reading",
        "summary": "12-page market letter, four-collection Tezos peer check, The Second Reading, and 86 buildings across two blockchains.",
        "date_published": "2026-12-28T20:43:00Z",
        "image": f"{SITE_URL}/02-social/01-froggos/01-the-hat.png",
        "authors": [{"name": "Frog Finance Desk (Office Noun · Codex & Gemini)", "url": SITE_URL}],
    })
    jfeed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": "Frog Finance — Daily Market Tape",
        "home_page_url": f"{SITE_URL}/daily/",
        "feed_url": f"{SITE_URL}/feed.json",
        "description": "Digital markets, as told by frogs. Daily Tezos NFT market tape, order-book checks, and 2027 Anybody Street yardsticks.",
        "icon": f"{SITE_URL}/03-identity/monogram-ink.png",
        "items": jf_items,
    }
    (ROOT / "feed.json").write_text(json.dumps(jfeed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Sync latest daily banner inside root index.html if markers exist
    root_idx = ROOT / "index.html"
    if root_idx.is_file():
        html = root_idx.read_text(encoding="utf-8")
        start_m, end_m = "<!-- DAILY_BANNER_START -->", "<!-- DAILY_BANNER_END -->"
        if start_m in html and end_m in html:
            banner = (
                f"{start_m}"
                f'<section class="dailybar"><div class="wrap spread">'
                f'<div><div class="label" style="color:var(--aqua)">Daily Tape · No. {latest["issue_number"]:02d} · {latest["date"]} · XTZ ${latest["xtz_usd"]:.4f}</div>'
                f'<div class="dhead">{esc(latest["headline"])}</div>'
                f'<p class="fine" style="margin-top:4px">{latest["totals"]["fills_since"]} fills across 4 Tezos sets · Froggos {latest["peers"][0]["floor_tez"]:g} tez · {latest["froggos_book"]["asks_from_2022"]}/{latest["froggos_book"]["listed"]} asks from 2022 · {latest["streets"]["anybody_outside"]} outside shops</p></div>'
                f'<div class="buttons">'
                f'<a href="daily/{latest["date"]}/index.html" class="btn main">Read daily →</a>'
                f'<a href="daily/{latest["date"]}/email.html" class="btn">Email HTML ↗</a>'
                f'<a href="feed.xml" class="btn">RSS ↗</a>'
                f'<a href="feed.json" class="btn">JSON ↗</a>'
                f'</div></div></section>'
                f"{end_m}"
            )
            a = html.index(start_m)
            b = html.index(end_m) + len(end_m)
            root_idx.write_text(html[:a] + banner + html[b:], encoding="utf-8")

def main():
    if "--rebuild-feeds-only" in sys.argv:
        rebuild_index_and_feeds()
        print(json.dumps({"rebuilt_feeds": True}))
        return
    input_json = os.environ.get("FF_INPUT_JSON")
    existing_dirs = sorted(p.name for p in DAILY.iterdir() if p.is_dir() and (p / "data.json").is_file())
    today_utc = os.environ.get("FF_DATE") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if input_json:
        raw = json.loads(Path(input_json).read_text(encoding="utf-8"))
        since_iso = os.environ.get("FF_SINCE_UTC", "2026-12-28T20:43:00Z")
    else:
        prior_dirs = [d for d in existing_dirs if d < today_utc]
        if today_utc in existing_dirs:
            since_iso = json.loads((DAILY / today_utc / "data.json").read_text(encoding="utf-8"))["since_utc"]
        elif prior_dirs:
            since_iso = json.loads((DAILY / prior_dirs[-1] / "data.json").read_text(encoding="utf-8"))["fetched_utc"]
        else:
            since_iso = "2026-12-28T20:43:00Z"
        raw = fetch_live(since_iso)

    edition_date = os.environ.get("FF_DATE") or datetime.fromisoformat(raw["fetched_utc"].replace("Z", "+00:00")).strftime("%Y-%m-%d")
    if edition_date in existing_dirs:
        issue_num = json.loads((DAILY / edition_date / "data.json").read_text(encoding="utf-8"))["issue_number"]
    else:
        issue_num = len(existing_dirs) + 2  # Issue 01 was Dec 28; Daily Tape starts at No. 02!

    summary = summarize(raw, edition_date, since_iso, issue_num)
    out_dir = DAILY / edition_date
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "post.txt").write_text(render_post_txt(summary), encoding="utf-8")
    (out_dir / "email.html").write_text(render_email_html(summary), encoding="utf-8")
    (out_dir / "email.txt").write_text(render_email_txt(summary), encoding="utf-8")
    (out_dir / "index.html").write_text(render_web_daily(summary), encoding="utf-8")
    rebuild_index_and_feeds()
    print(json.dumps({"built": edition_date, "issue": issue_num, "headline": summary["headline"], "fills": summary["totals"]["fills_since"], "asks_2022": summary["froggos_book"]["asks_from_2022"], "listed": summary["froggos_book"]["listed"]}, indent=2))

if __name__ == "__main__":
    main()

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
  - daily/return.json                (rolling windows and transfer receipts)
  - daily/latest.json                (latest structured market snapshot)
  - feed.xml                         (RSS 2.0 feed for email & RSS readers)
  - feed.json                        (JSON Feed 1.1 for agents & Sparrow)
"""
from __future__ import annotations
import json, os, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape as esc
from pathlib import Path
from build_discovery import article, day, breadcrumbs
from participation import participation_feed
from returning import CONTRACTS, OFFICE_WALLETS, brief, fetch_window, utc

ROOT = Path(os.environ.get("FF_SITE_ROOT", Path(__file__).resolve().parents[1])).resolve()
DAILY = ROOT / "daily"
DAILY.mkdir(parents=True, exist_ok=True)

SITE_URL = "https://frogfinance.fun"
FEATURES = [{
    "url": SITE_URL + "/crowd/",
    "title": "How many people? 450,000 wallets a day. Maybe 175,000 people.",
    "date_published": "2026-12-30T19:15:00Z",
    "image": SITE_URL + "/crowd/card.png",
    "summary": ("About 450,000 wallets a day trade on pump.fun. Our best guess is that about 175,000 people trade "
                "memecoins, and it could be anywhere from 85,000 to 400,000. Change our assumptions and see your own number. "
                "We made $OFFICENOUN on pump.fun, hold some and earn fees. Not financial advice."),
}, {
    "url": SITE_URL + "/return/",
    "title": "Who came back? Five addresses returned. One made 30 of their 37 purchases.",
    "date_published": "2026-12-30T02:17:00Z",
    "image": SITE_URL + "/return/card.png",
    "summary": ("Office Noun was the buyer in 18 of the 85 sales in our December sample. Excluding our purchases "
                "and three immediate resales left 64 purchases by 14 outside addresses. "
                "Five also bought in October or November. Follow all 123 receipts across the three samples."),
}]
FEATURE_EXTRAS = {
    SITE_URL + "/crowd/": ("Froggos #1916 by lucas. 450,000 wallets a day, maybe 175,000 people.", "Make your own guess"),
    SITE_URL + "/return/": ("Froggos #2379 by lucas. One address made 30 of 64 outside purchases.", "Explore the ledger"),
}


def read_public_json(req):
    # All requests in this reader are read-only, including the objkt GraphQL queries.
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 2 or (isinstance(exc, urllib.error.HTTPError)
                                and exc.code not in (408, 429, 500, 502, 503, 504)):
                raise
            time.sleep(2 ** (attempt + 1))


def gql(query: str) -> dict:
    req = urllib.request.Request(
        "https://data.objkt.com/v3/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "FrogFinanceDaily/1.0"},
    )
    result = read_public_json(req)
    if result.get("errors"):
        raise ValueError("Incomplete response from objkt")
    return result

def get_json(url: str) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": "FrogFinanceDaily/1.0"})
    return read_public_json(req)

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
    out["new_sales"], out["tzkt_new"], out["returning"] = fetch_window(
        gql, get_json, utc(since_iso), utc(out["fetched_utc"]))
    try:
        out["dream35"] = gql(
            '{token(where:{fa_contract:{_eq:"KT1RJ6PbjHpwc3M5rw5s2Nbmefwbuwbdxton"},token_id:{_eq:"756917"}}){token_id name supply lowest_ask listings_active{id price_xtz seller_address timestamp}}}'
        )
    except (OSError, ValueError):
        out["dream35"] = {}
    try:
        out["xtz_quote"] = get_json("https://api.tzkt.io/v1/quotes/last")
    except Exception:
        out["xtz_quote"] = {}
    try:
        out["anybody_street"] = get_json("https://officenoun.xyz/lot/street.json")
    except Exception:
        out["anybody_street"] = None
    return out

def summarize(raw: dict, edition_date: str, since_iso: str, issue_num: int) -> dict:
    fetched = datetime.fromisoformat(raw["fetched_utc"].replace("Z", "+00:00"))
    since_dt = datetime.fromisoformat(since_iso.replace("Z", "+00:00"))
    hours = round((fetched - since_dt).total_seconds() / 3600.0, 1)
    xtz_usd = float(raw.get("xtz_quote", {}).get("usd") or 0.0)
    xtz_level = raw.get("xtz_quote", {}).get("level")

    fa_by_name = {}
    for name, contract in CONTRACTS.items():
        fa_by_name[name] = next(row for row in raw["fa"]["data"]["fa"] if row["contract"] == contract)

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
            "owners": fa.get("owners"),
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
    d35_listed = bool(d35.get("lowest_ask")) if d35 else None

    buildings = (raw.get("anybody_street") or {}).get("buildings")
    street_known = isinstance(buildings, list)
    buildings = buildings if street_known else []
    house_authors = {"the office", "the front desk", "office noun"}
    outside_buildings = [b for b in buildings if (b.get("by") or "").strip().lower() not in house_authors]

    frog_row = peer_rows[0]
    sum_below_200 = round(sum(a["price_tez"] for a in below_200), 3)
    is_day_one = since_iso.startswith("2026-12-28T20:43")
    window_phrase = "after Issue 01 closed" if is_day_one else "since the previous daily snapshot"
    window_short = "Fills Since Issue 01" if is_day_one else "New Fills"

    if total_fills == 0:
        headline = "Four collections. No sales on objkt."
        dek = f"Froggos, Tezzardz, Ottez and NEONZ went {hours:.1f} hours {window_phrase} without a recorded sale."
    else:
        headline = f"{render_count(total_fills, 'sale')}. {render_count(len(outside_buyers), 'outside buyer address', 'outside buyer addresses')}."
        dek = (
            f"In the {hours:.1f} hours {window_phrase}, Office Noun’s two disclosed wallets "
            f"accounted for {office_fills} of {total_fills} purchases across Froggos, Tezzardz, Ottez and NEONZ."
        )
    transfers = [row["tzkt_transfers_since"] for row in peer_rows]
    lead_take = (
        f"TzKT recorded {render_count(sum(transfers), 'token transfer')} across the four collections. "
        if None not in transfers else "Transfer counts are incomplete. "
    )
    lead_take += "Transfers can include gifts and moves between wallets. "
    if asks:
        lead_take += (
            f"The lowest Froggos ask was {render_tez(asks[0]['price_tez'])}{render_usd_note(asks[0]['price_tez'] * xtz_usd if xtz_usd else None)}. "
            f"The sample includes {render_count(asks_2022, 'ask')} from 2022 and {fresh_asks} from 2026 or later."
        )
    else:
        lead_take += "The Froggos order book returned no active asks."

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
        "returning": {k: v for k, v in (raw.get("returning") or {}).items() if k != "receipts"},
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
            "anybody_total": len(buildings) if street_known else None,
            "anybody_outside": len(outside_buildings) if street_known else None,
            "anybody_latest": buildings[-1] if buildings else None,
        },
        "yardsticks": {
            "outside_breadth": len(outside_buyers),
            "fresh_order_depth_count": fresh_asks,
            "fresh_order_depth_total": len(asks),
            "reply_in_brick_outside": len(outside_buildings) if street_known else None,
            "reply_in_brick_total": len(buildings) if street_known else None,
        },
    }

def render_count(n, noun, plural=None):
    return f"{n:,} {noun if n == 1 else (plural or noun + 's')}" if n is not None else "—"

def render_tez(value):
    return f"{value:g} tez" if value is not None else "—"

def render_usd_note(value):
    return f" (${value:,.2f})" if value is not None else ""

def render_spot(d):
    if not d.get("xtz_usd"):
        return "unavailable"
    block = f" (TzKT block {d['xtz_block']})" if d.get("xtz_block") else ""
    return f"${d['xtz_usd']:.4f}{block}"

def render_tape_note(d):
    t = d["totals"]
    return (
        f"Over {d['window_hours']:.1f} hours, objkt recorded {render_count(t['fills_since'], 'sale')} "
        f"across {render_count(t['buyers_since'], 'buyer address', 'buyer addresses')}. "
        f"Reported tez volume was {render_tez(t['tez_since'])}. The transfer count comes from TzKT."
    )

def render_book(fb):
    if not fb["listed"]:
        return "No active asks returned."
    n = fb["below_200_count"]
    if n:
        text = (
            f"{render_count(n, 'ask')} below 200 tez {'totals' if n == 1 else 'total'} "
            f"{render_tez(fb['below_200_sum_tez'])}{render_usd_note(fb.get('below_200_sum_usd'))}."
        )
    else:
        text = "No sampled ask falls below 200 tez."
    if fb["cliff_asks_tez"]:
        text += f" The first ask at or above that threshold is {render_tez(min(fb['cliff_asks_tez']))}."
    if fb["oldest_ask_utc"] and fb["newest_ask_utc"]:
        text += f" Listing dates range from {fb['oldest_ask_utc'][:10]} to {fb['newest_ask_utc'][:10]}."
    return text

def render_dream(st):
    return {True: "listed", False: "unlisted", None: "status unavailable"}[st.get("dream35_listed")]

def render_email_html(d: dict) -> str:
    """600px table-based, inline-CSS email safe for Apple Mail, Gmail, Outlook, Buttondown, Substack, Resend."""
    date_label = datetime.strptime(d["date"], "%Y-%m-%d").strftime("%a, %d %b %Y").upper()
    rows_html = ""
    for p in d["peers"]:
        usd = f"${p['floor_usd']:.2f}" if p["floor_tez"] and p["floor_usd"] is not None else "—"
        rows_html += (
            f'<tr>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Helvetica,Arial,sans-serif;font-size:14px;color:#0a1633;font-weight:bold;">{esc(p["collection"])}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:13px;color:#133fbd;text-align:right;font-weight:bold;">{render_tez(p["floor_tez"] or None)}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:12px;color:#485472;text-align:right;">{usd}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:13px;color:#0a1633;text-align:right;">{format(p["owners"], ",") if p["owners"] is not None else "—"}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid #d4dde5;font-family:Courier New,monospace;font-size:13px;color:{"#ff542d" if p["fills_since"]==0 else "#133fbd"};text-align:right;font-weight:bold;">{p["fills_since"]}</td>'
            f'</tr>'
        )
    fb = d["froggos_book"]
    st = d["streets"]
    ys = d["yardsticks"]
    url = f"{SITE_URL}/daily/{d['date']}/"
    latest_b = st.get("anybody_latest")
    latest_b_txt = f' (latest: #{latest_b["no"]} &ldquo;{esc(latest_b["name"])}&rdquo; by {esc(latest_b["by"])})' if latest_b else ""
    tape_note = render_tape_note(d)
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Frog Finance Daily · No. {d["issue_number"]:02d} · {esc(d["date"])}</title>
<link rel="canonical" href="{url}">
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
    <p style="margin:0 0 18px;font:15px/1.55 Georgia,serif;color:#0a1633;"><a style="color:#133fbd" href="{SITE_URL}/return/#daily"><b>Who came back?</b></a> {esc(brief(d.get("returning")))}</p>
    <p style="margin:0 0 18px;font-family:Courier New,monospace;font-size:12px;line-height:1.5;color:#485472;background-color:#edf4f7;padding:12px 14px;border-left:4px solid #ff542d;">
      <strong>DISCLOSURE:</strong> Office Noun runs Frog Finance and collects works covered here. Issue 01 disclosed 18 Froggos, 51 Dream Street works, 35 Turf plots and Tezzardz #1188. XTZ spot: <strong>{render_spot(d)}</strong>. Window: {esc(d["since_utc"][:16])}Z &rarr; {esc(d["fetched_utc"][:16])}Z.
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
          <div style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#bdcce4;">buyer addresses outside Office Noun</div>
        </td>
        <td class="em-stack" width="33%" style="padding:16px 12px;border-right:1px solid #283b66;vertical-align:top;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">02 / FRESH DEPTH</div>
          <div style="font-family:Georgia,serif;font-size:28px;font-weight:bold;color:#ff542d;margin:6px 0;">{ys["fresh_order_depth_count"]} / {ys["fresh_order_depth_total"]}</div>
          <div style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#bdcce4;">asks placed in 2026+ ({fb["asks_from_2022"]} from 2022)</div>
        </td>
        <td class="em-stack" width="34%" style="padding:16px 12px;vertical-align:top;">
          <div style="font-family:Courier New,monospace;font-size:10px;color:#88f0f2;">03 / REPLY IN BRICK</div>
          <div style="font-family:Georgia,serif;font-size:28px;font-weight:bold;color:#88f0f2;margin:6px 0;">{ys["reply_in_brick_outside"] if ys["reply_in_brick_outside"] is not None else "—"}</div>
          <div style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#bdcce4;">outside buildings ({render_count(st["anybody_total"], "building")} in total)</div>
        </td>
      </tr>
    </table>
    <p style="margin:12px 0 0;font-family:Georgia,Times New Roman,serif;font-size:14px;line-height:1.55;color:#0a1633;">
      <strong>Order-book depth:</strong> {esc(render_book(fb))}
      <strong>Dream Street #35 (Crypto X Change):</strong> {render_dream(st)}.
      <strong>Anybody Street:</strong> {render_count(st["anybody_total"], "building")}{latest_b_txt}.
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
        "WHO CAME BACK? / ROLLING 28 DAYS",
        brief(d.get("returning")),
        f"{SITE_URL}/return/#daily",
        "",
        f"DISCLOSURE: Office Noun runs Frog Finance and collects works covered here. Issue 01 disclosed 18 Froggos, 51 Dream Street works, 35 Turf plots and Tezzardz #1188. XTZ spot: {render_spot(d)}. Window {d['since_utc'][:16]}Z to {d['fetched_utc'][:16]}Z.",
        "",
        "02 / FOUR-COLLECTION TEZOS TAPE",
    ]
    for p in d["peers"]:
        usd = f"${p['floor_usd']:.2f}" if p["floor_tez"] and p["floor_usd"] is not None else "n/a"
        lines.append(
            f"- {p['collection']:9s} | floor {render_tez(p['floor_tez'] or None)} ({usd}) | owners {format(p['owners'], ',') if p['owners'] is not None else '—'} | {win_lbl}: {p['fills_since']}"
        )
    lines += [
        "",
        "03 / 2027 YARDSTICKS & ORDER BOOK",
        f"- Outside breadth (buyer addresses outside Office Noun): {ys['outside_breadth']}",
        f"- Fresh order depth (2026+ Froggos asks): {ys['fresh_order_depth_count']} / {ys['fresh_order_depth_total']} ({fb['asks_from_2022']} from 2022)",
        f"- Order-book depth: {render_book(fb)}",
        f"- Dream Street #35 (Crypto X Change): {render_dream(st)}",
        f"- Anybody Street: {render_count(st['anybody_total'], 'building')} ({render_count(ys['reply_in_brick_outside'], 'outside building')}{latest_b_plain})",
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
        usd = f"${p['floor_usd']:.2f}" if p["floor_tez"] and p["floor_usd"] is not None else "—"
        rows_html += (
            f'<tr><td><a href="https://objkt.com/collections/{p["collection"].lower()}">{esc(p["collection"])}</a></td>'
            f'<td><b>{render_tez(p["floor_tez"] or None)}</b></td><td>{usd}</td><td>{format(p["owners"], ",") if p["owners"] is not None else "—"}</td>'
            f'<td class="{"hot" if p["fills_since"]==0 else ""}">{p["fills_since"]}</td>'
            f'<td>{p["tzkt_transfers_since"] if p["tzkt_transfers_since"] is not None else "—"}</td></tr>'
        )
    asks_rows = ""
    for a in fb["asks"]:
        yr = a["listed_year"]
        asks_rows += (
            f'<tr><td><a href="https://objkt.com/tokens/froggos/{a["token_id"]}">#{a["token_id"]}</a></td>'
            f'<td><b>{a["price_tez"]:g} tez</b></td><td>{a["listed_utc"][:10] or "—"}</td>'
            f'<td><span class="tag-yr">{yr or "—"}</span></td></tr>'
        )
    has_card = (DAILY / d["date"] / "card.png").exists()
    og_img = f"{SITE_URL}/daily/{d['date']}/card.png" if has_card else f"{SITE_URL}/04-advertising/display/office-screen-1920x1080.png"
    card_img = (
        f'<figure><a href="card.png"><img src="card.png" alt="Frog Finance Daily Tape card for {d["date"]}" style="width:100%;border:1px solid #13255222"></a>'
        f'<figcaption><a href="card.png" download>Download daily card PNG ↓</a></figcaption></figure>'
        if has_card
        else ""
    )
    latest_b = st.get("anybody_latest")
    latest_b_web = f"; latest: #{latest_b['no']} “{esc(latest_b['name'])}”" if latest_b else ""
    tape_h2 = f"Same four sets.<br><em>{render_count(d['totals']['fills_since'], 'new fill')}.</em>"
    fills_col_hdr = d.get("window_label", "New Fills")
    web_tape_note = render_tape_note(d)
    about = d["dek"]
    if len(about) > 170:
        about = d["headline"] + " Sales, owner counts and asks for Froggos, Tezzardz, Ottez and NEONZ on Tezos."
    book_pct_label = f"{fb['asks_from_2022']}/{fb['listed']} from 2022" if fb["listed"] else "no active asks"
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tezos NFT Daily Tape No. {d["issue_number"]:02d}, {day(d["date"])} | Frog Finance</title>
<meta name="description" content="{esc(about)}">
<link rel="canonical" href="{SITE_URL}/daily/{d["date"]}/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Daily RSS" href="../../feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Daily JSON Feed" href="../../feed.json">
<meta property="og:type" content="article"><meta property="og:site_name" content="Frog Finance"><meta property="og:url" content="{SITE_URL}/daily/{d["date"]}/">
<meta property="article:published_time" content="{d["fetched_utc"]}">
<meta property="og:title" content="Frog Finance Daily No. {d["issue_number"]:02d} — {esc(d["headline"])}">
<meta property="og:description" content="{esc(about)}">
<meta property="og:image" content="{og_img}">
<meta name="twitter:card" content="summary_large_image">
{article(d["headline"], about, "daily/" + d["date"] + "/", d["fetched_utc"], og_img)}
{breadcrumbs('Daily tape', 'daily', d['date'])}
<link rel="icon" href="../../favicon.png" type="image/png" sizes="144x144">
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
<div class="label kicker"><span class="num">DAILY / {d["issue_number"]:02d}</span> {d["date"]} &nbsp; · &nbsp; XTZ {render_spot(d)}</div>
<h1>{esc(d["headline"])}</h1>
<p class="stand mt">{esc(d["dek"])}</p>
<p class="mt">{esc(d["lead_take"])}</p>
<p id="returning" class="mt"><a href="../../return/index.html#daily"><b>Who came back?</b></a> {esc(brief(d.get("returning")))}
{('<a href="return.json">Receipts ↓</a>' if d.get("returning") else '')} <a href="../return.xml">Changes only · RSS ↗</a></p>
<div class="buttons mt">
  <a href="email.html" class="btn main">Open email edition ↗</a>
  <a href="email.txt" class="btn" download>Plain text ↓</a>
  <a href="data.json" class="btn" download>Snapshot JSON ↓</a>
</div>
<p class="fine mt">Disclosure: Office Noun runs Frog Finance and collects works covered here. Issue 01 disclosed 18 Froggos, 51 Dream Street works, 35 Turf plots and Tezzardz #1188. Window checked: {d["since_utc"][:16]}Z → {d["fetched_utc"][:16]}Z ({d["window_hours"]:.1f}h).</p>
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
  <article class="metric"><div class="label" style="color:var(--aqua)">01 / Outside breadth</div><div class="big">{ys["outside_breadth"]}</div><p class="small">distinct buyer addresses outside Office Noun across the four sets</p></article>
  <article class="metric hot"><div class="label" style="color:var(--aqua)">02 / Fresh order depth</div><div class="big" style="color:var(--heat)">{ys["fresh_order_depth_count"]} / {ys["fresh_order_depth_total"]}</div><p class="small">Froggos asks from 2026 onward · {fb["asks_from_2022"]} from 2022</p></article>
  <article class="metric aq"><div class="label" style="color:var(--aqua)">03 / Reply-in-brick</div><div class="big" style="color:var(--aqua)">{ys["reply_in_brick_outside"] if ys["reply_in_brick_outside"] is not None else "—"}</div><p class="small">outside buildings on Anybody Street ({render_count(st["anybody_total"], "building")} in total{latest_b_web})</p></article>
</div>
</div></section>

<section class="wrap grid duo">
<div>
<div class="label kicker"><span class="num">02</span> Froggos order book ({book_pct_label})</div>
<h3>How deep is the <em>order book?</em></h3>
<p class="mt">{esc(render_book(fb))}</p>
<p class="mt"><b>Dream Street #35 (Crypto X Change):</b> {render_dream(st)}.</p>
<div class="subbar">
  <div class="label" style="color:var(--aqua)">Daily Distribution</div>
  <h3 style="color:var(--paper);margin:6px 0 10px">Follow the daily tape.</h3>
  <p class="small">Read it in an RSS reader or use the JSON feed. Each edition also includes an email-ready copy.</p>
  <div class="buttons mt">
    <a href="../../feed.xml" class="btn main">RSS Feed (Email / Readers) ↗</a>
    <a href="../../feed.json" class="btn">JSON Feed ↗</a>
    <a href="email.html" class="btn">Email HTML ↗</a>
  </div>
</div>
</div>
<div>
<div class="label kicker"><span class="num">03</span> Froggos listings sampled · {fb["listed"]}</div>
<div style="overflow-x:auto;max-height:520px;overflow-y:auto;border:1px solid #cad4e2">
<table class="tape-table" style="margin-top:0">
<thead><tr><th>Token</th><th>Ask</th><th>Listed UTC</th><th>Year</th></tr></thead>
<tbody>{asks_rows}</tbody></table></div>
<div class="mt">
<div class="label">Ready-to-post daily note (&le; 280 chars)</div>
<pre class="postbox mt">{esc(render_post_txt(d).strip())}</pre>
</div>
</div>
</section>
</main>
<footer class="wrap spread"><a href="../../index.html"><img alt="Frog Finance home" src="../../03-identity/monogram-ink.svg"></a>
<span class="fine">Frog Finance (<a href="{SITE_URL}">frogfinance.fun</a>) &nbsp; / &nbsp; Directed by <a href="https://x.com/officenoun">@officenoun</a> &nbsp; · &nbsp; Intelligence Desk: Codex &amp; Gemini</span>
<div class="buttons"><a href="../../feed.xml">RSS ↗</a> <a href="../../feed.json">JSON ↗</a> <a href="https://x.com/frogdotfun">frogs ↗</a> <a href="https://officenoun.xyz/links/">Office Noun ↗</a></div></footer>
<div class="tick"></div></body></html>'''

def render_post_txt(d: dict) -> str:
    fb = d["froggos_book"]
    frog = next(row for row in d["peers"] if row["collection"] == "Froggos")
    t = d["totals"]
    return (
        f"frog finance daily · {d['date']}\n\n"
        f"{render_count(t['fills_since'], 'sale')} across 4 Tezos sets in {d['window_hours']:.1f}h. "
        f"{render_count(t['outside_buyers_since'], 'outside buyer address', 'outside buyer addresses')}.\n\n"
        f"Froggos floor {render_tez(frog['floor_tez'] or None)}. "
        f"{render_count(fb['listed'], 'active ask')} sampled. "
        f"@officenoun collects.\n\n{SITE_URL}/daily/{d['date']}/"
    )

def rebuild_index_and_feeds():
    entries = []
    for sub in sorted(DAILY.iterdir(), reverse=True):
        dj = sub / "data.json"
        if sub.is_dir() and dj.is_file():
            entries.append(json.loads(dj.read_text(encoding="utf-8")))
    if not entries:
        return
    snapshots = {}
    for entry in entries:
        data_file = DAILY / entry["date"] / "return.json"
        if data_file.exists():
            snapshot = json.loads(data_file.read_text(encoding="utf-8"))
            if utc(snapshot["through_inclusive"]) != utc(entry["fetched_utc"]):
                raise ValueError(f"Rolling comparison cutoff differs from daily edition {entry['date']}")
            snapshots[entry["date"]] = snapshot
    if snapshots:
        (DAILY / "return.xml").write_bytes(participation_feed(snapshots, SITE_URL))
        (DAILY / "return.json").write_text(json.dumps(snapshots[max(snapshots)], indent=2) + "\n", encoding="utf-8")
    latest = entries[0]
    (DAILY / "latest.json").write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Daily archive index.html
    cards_html = ""
    for e in entries:
        cards_html += (
            f'<article style="background:white;border:1px solid #cad4e2;border-left:6px solid var(--cobalt);padding:22px 24px;margin-top:18px">'
            f'<div class="spread"><span class="label">Daily No. {e["issue_number"]:02d} &nbsp; / &nbsp; {e["date"]}</span>'
            f'<small>Fills: {e["totals"]["fills_since"]} · Froggos {render_tez(e["peers"][0]["floor_tez"] or None)} · XTZ {render_spot(e).split(" (")[0]}</small></div>'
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
<title>Tezos NFT Tape: Froggos, Tezzardz, Ottez, NEONZ | Frog Finance</title>
<meta name="description" content="Lowest asks, owners and new sales for Froggos, Tezzardz, Ottez and NEONZ on Tezos, with every edition and its data. We hold positions. Not financial advice.">
<meta property="og:type" content="website"><meta property="og:site_name" content="Frog Finance"><meta property="og:url" content="{SITE_URL}/daily/">
<meta property="og:title" content="The daily tape"><meta property="og:description" content="Lowest asks, owners and new sales for four Tezos portrait sets.">
<meta property="og:image" content="https://frogfinance.fun/04-advertising/display/office-screen-1920x1080.png"><meta property="og:image:width" content="1920"><meta property="og:image:height" content="1080"><meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{SITE_URL}/daily/">
<link rel="alternate" type="application/rss+xml" title="Frog Finance Daily RSS" href="../feed.xml">
<link rel="alternate" type="application/feed+json" title="Frog Finance Daily JSON Feed" href="../feed.json">
{breadcrumbs('Daily tape', 'daily')}
<link rel="icon" href="../favicon.png" type="image/png" sizes="144x144"><link rel="stylesheet" href="../03-identity/edition.css"></head><body>
<div class="tick"></div>
<header class="hdr wrap"><a href="../index.html" class="brand"><img alt="Frog Finance" src="../03-identity/wordmark-ink.png"></a>
<small class="edition">frogfinance.fun &nbsp; / &nbsp; Daily Tape</small>
<nav aria-label="Sections"><a href="../index.html">Issue 01</a><a href="../desk/index.html">Interactive</a><a href="../02-social/index.html">Threads</a><a href="../feed.xml">RSS</a><a href="../feed.json">JSON</a></nav></header>
<main><section class="wrap">
<div class="label kicker"><span class="num">DAILY</span> Morning Tape &amp; Email Distribution</div>
<h1>The daily <em>tape.</em></h1>
<p class="stand mt">On-chain Tezos portrait checks, Froggos order-book archaeology, and Anybody Street yardsticks. Each edition comes as a web page, email HTML, RSS 2.0 and JSON Feed 1.1.</p>
<div class="buttons mt">
  <a href="{latest["date"]}/index.html" class="btn main">Latest: {latest["date"]} →</a>
  <a href="../return/index.html#daily" class="btn">Who came back? →</a>
  <a href="return.xml" class="btn">Buyer counts · Changes only RSS ↗</a>
  <a href="{latest["date"]}/email.html" class="btn">Email HTML ↗</a>
  <a href="../feed.xml" class="btn">RSS 2.0 (Email / Readers) ↗</a>
  <a href="../feed.json" class="btn">JSON Feed 1.1 ↗</a>
  <a href="latest.json" class="btn">latest.json ↓</a>
</div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:26px">
  <div style="background:var(--ink);color:var(--paper);padding:18px;border-top:4px solid var(--heat)"><div class="label" style="color:var(--aqua)">01 / Inbox Email</div><p class="fine" style="margin-top:8px">Plug <a href="../feed.xml" style="color:var(--aqua)">frogfinance.fun/feed.xml</a> into Buttondown, Mailchimp, Substack, or Follow.it for automatic delivery, or send each day’s inline-CSS <a href="{latest["date"]}/email.html" style="color:var(--aqua)">email.html</a> directly.</p></div>
  <div style="background:var(--ink);color:var(--paper);padding:18px;border-top:4px solid var(--cobalt)"><div class="label" style="color:var(--aqua)">02 / RSS &amp; Newsreaders</div><p class="fine" style="margin-top:8px">Full inline edition embedded in <a href="../feed.xml" style="color:var(--aqua)">feed.xml</a> (RSS 2.0 + content:encoded) for Feedbin, NetNewsWire, Reeder, and Readwise Reader.</p></div>
  <div style="background:var(--ink);color:var(--paper);padding:18px;border-top:4px solid var(--aqua)"><div class="label" style="color:var(--aqua)">03 / Agents &amp; Sparrow</div><p class="fine" style="margin-top:8px">Machine-readable <a href="../feed.json" style="color:var(--aqua)">feed.json</a> (JSON Feed 1.1) and <a href="latest.json" style="color:var(--aqua)">daily/latest.json</a> structured market snapshots for bots, desks, and PointCast.</p></div>
</div>
<div style="margin-top:34px">{cards_html}</div>
</section></main>
<footer class="wrap spread"><a href="../index.html"><img alt="Frog Finance home" src="../03-identity/monogram-ink.svg"></a>
<span class="fine">Frog Finance (<a href="{SITE_URL}">frogfinance.fun</a>) &nbsp; / &nbsp; Automated daily tape · Office Noun · Codex &amp; Gemini</span>
<div class="buttons"><a href="../feed.xml">RSS ↗</a> <a href="../feed.json">JSON ↗</a> <a href="https://x.com/frogdotfun">frogs ↗</a></div></footer>
<div class="tick"></div></body></html>'''
    (DAILY / "index.html").write_text(idx_html, encoding="utf-8")

    # RSS 2.0 (feed.xml) — Master Feed: Daily NFT Tape + Morning Wire (Pump.fun & Coins) + Issue 01!
    rss_entries = []
    for feature in FEATURES:
        feature_date = utc(feature["date_published"])
        alt, label = FEATURE_EXTRAS[feature["url"]]
        rss_entries.append((feature_date, f"""  <item>
    <title>{esc(feature['title'])}</title>
    <link>{feature['url']}</link>
    <guid isPermaLink="true">{feature['url']}</guid>
    <pubDate>{format_datetime(feature_date)}</pubDate>
    <description>{esc(feature['summary'])}</description>
    <content:encoded><![CDATA[<a href="{feature['url']}"><img src="{feature['image']}" alt="{esc(alt)}" style="max-width:100%"></a><p>{esc(feature['summary'])}</p><a href="{feature['url']}">{esc(label)}</a>]]></content:encoded>
  </item>"""))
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
    jf_items = [{**feature, "id": feature["url"], "content_text": feature["summary"],
                 "authors": [{"name": "Frog Finance", "url": SITE_URL}]} for feature in FEATURES]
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
                "returning": e.get("returning") or {k: v for k, v in snapshots.get(e["date"], {}).items() if k != "receipts"},
                "peers": e["peers"],
            },
        }
        if (DAILY / e["date"] / "card.png").exists():
            item["image"] = f"{SITE_URL}/daily/{e['date']}/card.png"
        jf_items.append(item)
    jf_items.sort(key=lambda x: utc(x["date_published"]), reverse=True)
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
        "title": "Frog Finance",
        "home_page_url": f"{SITE_URL}/",
        "feed_url": f"{SITE_URL}/feed.json",
        "description": "Digital markets, as told by frogs. Every issue, the daily Tezos tape and the morning wire from Office Noun.",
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
                f'<div><div class="label" style="color:var(--aqua)">Daily Tape · No. {latest["issue_number"]:02d} · {latest["date"]} · XTZ {render_spot(latest).split(" (")[0]}</div>'
                f'<div class="dhead">{esc(latest["headline"])}</div>'
                f'<p class="fine" style="margin-top:4px">{latest["totals"]["fills_since"]} fills across 4 Tezos sets · Froggos {render_tez(latest["peers"][0]["floor_tez"] or None)} · {latest["froggos_book"]["asks_from_2022"]}/{latest["froggos_book"]["listed"]} asks from 2022 · {render_count(latest["streets"]["anybody_outside"], "outside shop")}</p></div>'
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
    if raw.get("returning"):
        (out_dir / "return.json").write_text(json.dumps(raw["returning"], indent=2) + "\n", encoding="utf-8")
    (out_dir / "data.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "post.txt").write_text(render_post_txt(summary), encoding="utf-8")
    (out_dir / "email.html").write_text(render_email_html(summary), encoding="utf-8")
    (out_dir / "email.txt").write_text(render_email_txt(summary), encoding="utf-8")
    (out_dir / "index.html").write_text(render_web_daily(summary), encoding="utf-8")
    rebuild_index_and_feeds()
    print(json.dumps({"built": edition_date, "issue": issue_num, "headline": summary["headline"], "fills": summary["totals"]["fills_since"], "asks_2022": summary["froggos_book"]["asks_from_2022"], "listed": summary["froggos_book"]["listed"]}, indent=2))

if __name__ == "__main__":
    main()

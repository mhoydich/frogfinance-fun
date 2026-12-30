"""Frog Finance. Rebuild matched samples, or measure two contiguous 28-day windows."""
from __future__ import annotations
import csv
import json
import re
from collections import defaultdict, Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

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
TABLES = ("listing_sale", "offer_sale")
SPAN = timedelta(days=28)


def utc(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not d.tzinfo:
        raise ValueError("Timezone required")
    return d.astimezone(timezone.utc)


def iso(d):
    return d.isoformat().replace("+00:00", "Z")


def classify(rows):
    """Keep all receipts. Mark only an earlier purchase directly resold within the operation."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["collection"], row["token"], row["op"]].append(row)
        row["office"] = row["buyer"] in OFFICE_WALLETS
        row["onward"] = False
    for group in groups.values():
        group.sort(key=lambda r: int(r["transfer_id"]))
        for a, b in zip(group, group[1:]):
            a["onward"] = a["buyer"] == b["seller"]
    return sorted(rows, key=lambda r: int(r["transfer_id"]))


def outside(rows):
    return [r for r in rows if not r["office"] and not r["onward"]]


def matched(path):
    """Use the paper's immutable CSV. Reject drift in window bounds or wallet labels."""
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for r in rows:
        dt = utc(r["timestamp_utc"])
        if (r["office"] == "yes") != (r["buyer"] in OFFICE_WALLETS):
            raise ValueError("Unexpected Office Noun label")
        if (dt.year != 2026 or dt.month not in (10, 11, 12) or int(r["month"]) != dt.month
                or dt > dt.replace(day=28, hour=20, minute=43, second=0, microsecond=0)):
            raise ValueError("Outside the paper's matched samples")
        if not re.fullmatch(r"https://tzkt\.io/o[A-Za-z0-9]{50}", r["op"]):
            raise ValueError("Invalid transaction link")
        r["timestamp_utc"] = iso(dt)
        del r["token_record"], r["tzkt_id"], r["month"]
    if len({r["transfer_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate matched transfer")
    return classify(rows)


def measure(prior, current):
    prev = {r["buyer"] for r in outside(prior)}
    kept = outside(current)
    counts = Counter(r["buyer"] for r in kept)
    repeat = prev.intersection(counts)
    sets = defaultdict(set)
    for r in kept:
        sets[r["buyer"]].add(r["collection"])
    return {
        "prior_addresses": len(prev), "addresses": len(counts), "returning": len(repeat),
        "purchases": len(kept), "returning_purchases": sum(counts[a] for a in repeat),
        "largest_count": max(counts.values(), default=0),
        "multiple_sets": sum(len(s) > 1 for s in sets.values()),
        "raw_purchases": len(current),
        "office_purchases": sum(r["office"] for r in current),
        "outside_onward": sum(r["onward"] and not r["office"] for r in current),
    }


def rolling(rows, end):
    start, split = end - SPAN * 2, end - SPAN
    prior, current = [], []
    for r in rows:
        t = utc(r["timestamp_utc"])
        if start < t <= end:
            (prior if t <= split else current).append(r)
    return {"schema": "frogfinance.return/v1", "prior_start_exclusive": iso(start),
            "current_start_exclusive": iso(split), "through_inclusive": iso(end),
            **measure(prior, current), "receipts": prior + current}


def pages(fetch, size=100):
    # An indexer may enforce its own lower cap. Continue until empty.
    cursor = 0
    for _ in range(100):
        page = fetch(cursor, size)
        if not isinstance(page, list):
            raise ValueError("Expected a list from indexer")
        if not page:
            return
        for r in page:
            if int(r["id"]) <= cursor:
                raise ValueError("Indexer cursor failed to advance")
            cursor = int(r["id"])
            yield r
    raise ValueError("Incomplete indexer response")


def fetch_window(gql, get_json, since, cutoff):
    """Bound both sources to the same instant. One transfer may confirm only one purchase."""
    start = min(since, cutoff - 2 * SPAN)
    receipts, sales, transfers = [], {}, {}
    for name, contract in CONTRACTS.items():
        def get_transfers(cursor, size):
            query = urlencode({"token.contract": contract, "timestamp.gt": iso(start),
                "timestamp.le": iso(cutoff), "sort.asc": "id", "limit": size, "id.gt": cursor,
                "select": "id,timestamp,token.tokenId,from.address,to.address,transactionId"})
            return get_json("https://api.tzkt.io/v1/tokens/transfers?" + query)

        incoming = defaultdict(list)
        transfers[name] = []
        for tx in pages(get_transfers, 500):
            when = utc(tx["timestamp"])
            if not start < when <= cutoff:
                raise ValueError("Transfer outside requested period")
            incoming[str(tx["token.tokenId"]), tx.get("to.address"), when].append(tx)
            if when > since:
                transfers[name].append(tx)
        sales[name] = {"data": {t: [] for t in TABLES}}
        for table in TABLES:
            def get_sales(cursor, size):
                where = 'token:{fa_contract:{_eq:"%s"}},timestamp:{_gt:"%s",_lte:"%s"},id:{_gt:%d}' % (
                    contract, iso(start), iso(cutoff), cursor)
                query = ('{%s(where:{%s},order_by:{id:asc},limit:%d)'
                         '{id buyer_address seller_address price_xtz timestamp ophash token{token_id}}}') % (
                             table, where, size)
                reply = gql(query)
                if reply.get("errors"):
                    raise ValueError(f"objkt error for {name} {table}")
                return reply["data"][table]

            for s in pages(get_sales):
                when, token = utc(s["timestamp"]), str(s["token"]["token_id"])
                buyer, seller = s["buyer_address"], s["seller_address"]
                candidates = incoming[token, buyer, when]
                if not buyer or not seller or len(candidates) != 1 or not s["ophash"]:
                    raise ValueError(f"Unconfirmed or ambiguous {name} #{token} {table} {s['id']}")
                tx = candidates.pop()
                receipts.append({"collection": name, "token": token, "timestamp_utc": iso(when),
                    "buyer": buyer, "seller": seller, "op": "https://tzkt.io/" + s["ophash"],
                    "transfer_id": str(tx["id"]), "table": table, "row_id": str(s["id"])})
                if when > since:
                    sales[name]["data"][table].append(s)
    return sales, transfers, rolling(classify(receipts), cutoff)


def brief(stats):
    if not stats:
        return "The rolling comparison is unavailable for this edition."
    a, r, p, n = (stats[k] for k in ("addresses", "returning", "purchases", "largest_count"))
    if not a:
        return "No outside purchases in the latest 28 days. The prior 28 days had %d outside addresses." % stats["prior_addresses"]
    return (f"Of {a} outside addresses buying in the last 28 days, {r} also bought in the prior 28. "
            f"The busiest address made {n} of {p} purchases. We exclude Office Noun buys and same-operation resales by intermediaries.")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    rows = matched(root / "01-research/portrait-sales.csv")
    (root / "return/ledger.js").write_text("const purchases = " +
        json.dumps(rows, separators=(",", ":")).replace("<", r"\u003c") + ";\n", encoding="utf-8")
    print(measure([r for r in rows if r["timestamp_utc"][:7] < "2026-12"],
                  [r for r in rows if r["timestamp_utc"][:7] == "2026-12"]))

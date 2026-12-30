"""Offline verification using the published receipts and small boundary fixtures."""
from collections import Counter
from datetime import timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
import json
import unittest

from participation import participation_feed
from returning import SPAN, classify, iso, matched, measure, outside, pages, rolling, utc, fetch_window

ROOT = Path(__file__).resolve().parents[1]


class ReturnTest(unittest.TestCase):
    def setUp(self):
        self.rows = matched(ROOT / "01-research/portrait-sales.csv")
        self.oct, self.nov, self.dec = [[r for r in self.rows if utc(r["timestamp_utc"]).month == m]
                                       for m in (10, 11, 12)]

    def test_feature(self):
        js = (ROOT / "return/ledger.js").read_text()
        self.assertEqual(self.rows, json.loads(js.removeprefix("const purchases = ").strip().removesuffix(";")))
        self.assertEqual([len(self.oct), len(self.nov), len(self.dec)], [28, 10, 85])
        self.assertEqual([len(outside(m)) for m in (self.oct, self.nov, self.dec)], [28, 9, 64])
        self.assertEqual(measure(self.oct+self.nov, self.dec), {
            "prior_addresses":22, "addresses":14, "returning":5, "purchases":64,
            "returning_purchases":37, "largest_count":30, "multiple_sets":1, "raw_purchases":85,
            "office_purchases":18, "outside_onward":3})
        self.assertEqual([measure([], m)["addresses"] for m in (self.oct,self.nov)], [15,9])
        self.assertEqual({r["token"] for r in self.rows if r["onward"]}, {"5221", "5222", "2379"})
        rows = outside(self.dec)
        self.assertEqual(len({(r['collection'],r['token']) for r in rows}),63)
        by_set = {s: [r for r in rows if r['collection']==s] for s in {r['collection'] for r in rows}}
        self.assertEqual({s:(len(v),len({r["buyer"] for r in v})) for s,v in by_set.items()},
                         {"Tezzardz":(7,7), "Froggos":(18,2), "NEONZ":(31,2), "Ottez":(8,4)})
        self.assertEqual(len({r["timestamp_utc"][:10] for r in by_set["Tezzardz"]}),7)
        top = Counter(r["buyer"] for r in rows).most_common(1)[0][0]
        major = [r for r in rows if r["buyer"] == top]
        self.assertEqual({r["collection"] for r in major},{"NEONZ"})
        self.assertEqual((len({r["seller"] for r in major}),len({r["timestamp_utc"][:10] for r in major})),(16,7))

    def test_daily_receipts(self):
        saved = json.loads((ROOT / "daily/2026-12-29/return.json").read_text())
        rebuilt = rolling(classify(saved["receipts"]), utc(saved["through_inclusive"]))
        self.assertEqual(saved, rebuilt)
        self.assertEqual((rebuilt["returning"],rebuilt["addresses"]),(2,14))
        self.assertEqual({r["transfer_id"] for r in self.dec},
                         {r["transfer_id"] for r in saved["receipts"] if utc(r["timestamp_utc"]).month==12})

    def test_clock(self):
        end = utc("2026-12-29T23:43:52Z")
        rows = [dict(self.dec[0], timestamp_utc=iso(when), buyer=buyer, office=False, onward=False)
                for when,buyer in [(end-SPAN*2,"excluded"),(end-SPAN,"a"),(end,"a"),(end+timedelta(seconds=1),"b")]]
        result = rolling(rows, end)
        self.assertEqual((result["prior_addresses"],result["addresses"],result["returning"]), (1,1,1))
        self.assertEqual(len(result["receipts"]), 2)

    def test_reject_partial_data(self):
        self.assertEqual([x["id"] for x in pages(lambda c, _: [{"id":c+1}] if c<2 else [])], [1,2])
        with self.assertRaises(ValueError):
            list(pages(lambda c,_: [{"id": 1}]))
        end = utc("2026-12-29T23:43:52Z")
        row = {"id":1, "token":{"token_id":"1"}, "timestamp":iso(end), "buyer_address":"abc",
               "seller_address":"def", "ophash":"op"}
        with self.assertRaisesRegex(ValueError, "Unconfirmed"):
            fetch_window(lambda q:{"data":{"listing_sale":[row]}},lambda q:[],end-SPAN,end)
        with self.assertRaisesRegex(ValueError, "objkt error"):
            fetch_window(lambda q:{"errors":["rejected"]},lambda q:[],end-SPAN,end)

    def test_changes_only(self):
        base = measure(self.nov,self.dec)
        snapshots = {f"2026-12-{day}":dict(base, through_inclusive=f"2026-12-{day}T12:00:00Z")
                     for day in range(21, 27)}
        snapshots["2026-12-22"]["purchases"] += 1
        snapshots["2026-12-23"]["returning"] += 1
        snapshots["2026-12-24"]["addresses"] += 1
        snapshots["2026-12-25"]["multiple_sets"] += 1
        data = participation_feed(snapshots, "https://frogfinance.fun")
        items = ET.fromstring(data).findall("channel/item")
        self.assertEqual([item.findtext("guid").split("/")[-2] for item in items],
                         ["2026-12-26","2026-12-25","2026-12-24","2026-12-23","2026-12-21"])
        self.assertEqual(data,participation_feed(dict(reversed(list(snapshots.items()))),"https://frogfinance.fun"))


if __name__ == "__main__":
    unittest.main()

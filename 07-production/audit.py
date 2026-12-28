"""Read-only audit of Frog Finance No. 01. Run with Python 3.10+."""
from pathlib import Path
from datetime import datetime
from decimal import Decimal
from statistics import median
from collections import Counter, defaultdict
import csv, hashlib, json, re, struct, zipfile
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

P = Path(__file__).resolve().parent
R = P.parent
D = R / '01-research'

def load(name):
    return json.loads(name.read_text(encoding='utf-8'))

def source(name):
    return load(P / 'sources' / (name + '.json'))

def ledger(name):
    with (D / (name + '.csv')).open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))

def iso(stamp):
    return datetime.fromisoformat(stamp.replace('Z', '+00:00'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def dims(file):
    with file.open('rb') as f:
        h = f.read(24)
    assert h[:8] == b'\x89PNG\r\n\x1a\n', file
    return struct.unpack('>II', h[16:24])

def targets():
    class URLs(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []
        def handle_starttag(self, tag, attrs):
            for key, url in attrs:
                if key in ('src', 'poster', 'href') and url and not url.startswith(('#', 'data:')):
                    self.links.append(url)
    paths = []
    for p in [R / 'index.html', R / '02-social/index.html', R / '06-participate/index.html', P / 'index.html']:
        t = URLs()
        t.feed(p.read_text(encoding='utf-8'))
        for url in t.links:
            link = urlsplit(url)
            if link.scheme:
                assert link.scheme == 'https', (p, url)
                continue
            dest = (p.parent / unquote(link.path)).resolve()
            assert dest.is_relative_to(R) and dest.is_file(), (p, url)
            paths.append(dest)
    return len(paths)

def verify():
    if not __debug__:
        raise RuntimeError('Please run the audit without optimization.')
    data = load(D / 'findings.json')
    facts = data['froggos']
    wallets = set(facts['office_wallets'])
    raw = source('objkt-extract')
    tx = {str(t['id']): t for t in source('tzkt-transfers')}
    trades = ledger('froggos-sales-2026')
    offers = ledger('froggos-asks-28-dec')
    held = ledger('office-holdings')
    assert len(held) == len({r['froggo'] for r in held}) == 18
    assert {r['wallet'] for r in held} == wallets
    alltrades = {(table, str(v['id'])): v for part in ['year', 'remainder'] for table in ['listing', 'offer'] for v in raw[part][table + '_sale']}
    joins = {str(r['id']): r['listing'] for r in raw['listing_join']['listing_sale']}
    assert len(alltrades) == len(trades) == 41
    m = [r for r in trades if r['timestamp_utc'].startswith('2026-12')]
    for r in trades:
        event = alltrades[(r['trade'], r['objkt_row'])]
        assert event['token']['token_id'] == r['froggo'] and event['buyer_address'] == r['buyer']
        assert event['seller_address'] == r['seller'] and r['receipt'] == 'https://tzkt.io/' + event['ophash']
        assert int(r['price_xtz']) == event['price_xtz'] == Decimal(r['tez']) * 1000000
        assert iso(event['timestamp']) == iso(r['timestamp_utc']) <= iso(facts['as_of_utc'])
        assert (r['office'] == 'true') == (r['buyer'] in wallets)
        if r['trade'] == 'listing':
            order = joins[r['objkt_row']]
            assert str(order['id']) == r['listing_id'] and order['price_xtz'] == int(r['price_xtz'])
            assert (iso(r['timestamp_utc']) - iso(order['timestamp'])).days == int(r['days_listed'])
        if r in m:
            tr = tx[r['transfer_id']]
            assert (r['buyer'], r['froggo'], iso(r['timestamp_utc'])) == (tr['to.address'], tr['token.tokenId'], iso(tr['timestamp']))
    office = [r for r in m if r['buyer'] in wallets]
    box = [r for r in m if r['receipt'] == source('references')['six']]
    def spent(rs): return sum(int(v['price_xtz']) for v in rs)
    assert (len(m), len({r['buyer'] for r in m}), len({r['receipt'] for r in m}), len({r['froggo'] for r in m})) == (36, 5, 22, 35)
    assert len(office) == 17 and (spent(m), spent(office), spent(box)) == (1262167000, 1014272000, 915000000)
    assert round(100 * spent(office) / spent(m), 1) == 80.4 and round(100 * spent(box) / spent(m), 1) == 72.5
    assert median([int(r['price_xtz']) for r in m]) == 10500000
    assert len(box) == 6 and {r['froggo']: int(r['days_listed']) for r in box if r['froggo'] in ('431', '1220')} == {'431': 1686, '1220': 1800}
    assert sum(r['trade'] == 'listing' for r in m) == 34 and sum(r['listed_utc'].startswith('2022') for r in m) == 32
    assert median([int(r['days_listed']) for r in m if r['trade'] == 'listing']) == 1769
    # Order-book snapshot and cliff
    ask_vals = sorted(Decimal(r['lowest_tez']) for r in offers)
    assert len(offers) == 18 and ask_vals[:4] == [20, 20, 20, 21]
    assert [x for x in ask_vals if x < 200] == ask_vals[:15]
    assert sum(ask_vals[:15]) == 501 and ask_vals[15:] == [200, 700, 1000] and sum(ask_vals) == 2401
    assert {r['froggo']: Decimal(r['lowest_tez']) * 1000000 for r in offers} == {r['token_id']: r['lowest_ask'] for r in raw['asks']['token']}
    assert len({s['seller_address'] for r in raw['asks']['token'] for s in r['listings_active'] if s['price_xtz'] == 20000000}) == 3
    assert [raw['contract']['fa'][0][k] for k in ('items', 'owners', 'floor_price')] == [850, 283, 20000000]
    # Four-collection Tezos peer check & Second Reading microstructure
    peers = ledger('portrait-sales')
    comp = ledger('portrait-comparison')
    assert len(peers) == len({r['transfer_id'] for r in peers}) == 123
    assert len(comp) == 15
    assert all(r['buyer'] != r['seller'] for r in peers)
    by_mo = {mo: [r for r in peers if r['month'] == mo] for mo in ('10', '11', '12')}
    assert [len(by_mo[mo]) for mo in ('10', '11', '12')] == [28, 10, 85]
    assert [len({r['buyer'] for r in by_mo[mo]}) for mo in ('10', '11', '12')] == [15, 10, 17]
    assert sum(r['table'] == 'offer_sale' for r in by_mo['10']) == 20
    assert sum(r['table'] == 'listing_sale' for r in by_mo['12']) == 55
    assert sum(r['unconverted_currency'] == 'PEPE' for r in by_mo['12']) == 2
    dec_tez_mutez = sum(int(r['price_mutez']) for r in by_mo['12'] if r['price_mutez'])
    dec_off_mutez = sum(int(r['price_mutez']) for r in by_mo['12'] if r['price_mutez'] and r['office'] == 'yes')
    assert dec_tez_mutez == 4357796000 and dec_off_mutez == 2014272000
    assert round(100 * dec_off_mutez / dec_tez_mutez, 1) == 46.2
    assert any(r['collection'] == 'Tezzardz' and r['token'] == '1188' and r['office'] == 'yes' and int(r['price_mutez']) == 1000000000 for r in by_mo['12'])
    by_op = defaultdict(list)
    for r in by_mo['12']:
        by_op[(r['collection'], r['token'], r['op'])].append(r)
    flips = {k: v for k, v in by_op.items() if len(v) > 1}
    assert len(flips) == 3
    assert all(any(x['buyer'] == 'tz1PYDP6JYaLDfmFE6UsZCFGyu1w9gu97WSn' for x in v) for v in flips.values())
    # Dream Street
    ds = ledger('dream-street-catalogue')
    db = raw['dream_sales']
    assert len(ds) == 52 and len(db) == len({s['token_id'] for s in db}) == 51
    assert len({x['ophash'] for x in db}) == 5 and len({x['seller_address'] for x in db}) == 33
    assert sum('All pictures can be linked' in x['description'] for x in raw['dream']) == 50
    assert sum('No.042' in x['work'] for x in ds) == 2
    assert [x['token_id'] for x in ds if not x['paid_tez'] and x['supply'] == '2'] == ['756917']
    assert sum(x['price_xtz'] for x in db) == 182131000
    for a in db:
        b = next(x for x in ds if x['token_id'] == a['token_id'])
        assert a['buyer_address'] in wallets and a['price_xtz'] == Decimal(b['paid_tez']) * 1000000
        assert b['receipt'].endswith(a['ophash']) and iso(b['sold_utc']) == iso(a['timestamp'])
        assert (P / 'originals/dream-street' / b['local_file']).is_file()
    # Turf
    eth = source('ethereum-extract')
    turf = ledger('turf-transfers')
    baskets = ledger('turf-baskets')
    assert len(turf) == len(eth['owners']) == len(eth['logs']) == 35
    assert len(baskets) == len(eth['receipts']) == len(eth['transactions']) == 6
    assert int(eth['at']['number'], 16) == 26731326
    for r in turf:
        rec = next(t for t in eth['logs'] if int(t['topics'][3], 16) == int(r['plot']))
        owner = next(x for x in eth['owners'] if str(x['token_id']) == r['plot'])
        assert rec['address'] == data['turf']['contract']
        assert r['to_address'] == data['turf']['receiver'] == r['owner_address'] == '0x' + owner['result'][-40:] == '0x' + rec['topics'][2][-40:]
        assert r['receipt'].endswith(rec['transactionHash'])
        assert abs(int(r['x']) - 2) + abs(int(r['y']) - 23) == int(r['blocks'])
    assert {r['plot']: int(r['blocks']) for r in turf if r['plot'] in ('1782', '3912', '4130')} == {'1782': 0, '3912': 3, '4130': 38}
    for b in baskets:
        txn = next(t for t in eth['transactions'] if b['transaction'].endswith(t['hash']))
        rc = next(x for x in eth['receipts'] if x['transactionHash'] == txn['hash'])
        assert rc['status'] == '0x1' and int(txn['value'], 16) == int(b['gross_tx_value_wei'])
        assert int(rc['gasUsed'], 16) * int(rc['effectiveGasPrice'], 16) == int(b['gas_wei'])
        assert sorted(b['plots'].split()) == sorted(x['plot'] for x in turf if x['receipt'] == b['transaction'])
    assert sum(int(x['gross_tx_value_wei']) for x in baskets) == 119237200000000000
    assert sum(int(x['other_erc1155_transfer_logs']) > 0 for x in baskets) == 2
    # Art provenance
    works = source('art-index')
    assert Counter(c['collection'] for c in works) == Counter({'Dream Street': 51, 'Turf': 35, 'Froggos': 19})
    assert len(works) == len(source('artwork-provenance')) == 105
    for obj in works:
        f = P / obj['path']
        original = source('artwork-provenance')[f.name]
        assert f.stat().st_size == original['bytes'] and sha(f) == original['sha256'] == obj['sha256'], f
    assert {x['fname'] for x in works if x['collection'] == 'Froggos'} - {'f' + r['froggo'] + '.png' for r in held} == {'f1710.png'}
    # Social, ads, films, deck, PDF, domain
    stories = load(R / '02-social/threads.json')
    assert len(stories) == 2
    for story in stories:
        assert len(story['posts']) == 10
        for n, x in enumerate(story['posts'], 1):
            assert x['index'] == n and x['text'].startswith(str(n) + '/10  ') and x['weight'] <= 280
            assert x['alt'] and dims(R / '02-social' / story['dir'] / x['filename']) == (1200, 1500)
        assert all(a in story['posts'][-1]['text'] for a in ('@officenoun', 'https://officenoun.xyz/links/', 'https://nounsmoney.xyz/links/'))
    for folder, count in [('print', 4), ('display', 6), ('placements', 4)]:
        files = list((R / '04-advertising' / folder).glob('*.png'))
        assert len(files) == count
        for f in files:
            if folder == 'print': assert dims(f) == (2400, 3000)
            elif folder == 'display': assert dims(f) == tuple(map(int, f.stem.split('-')[-1].split('x')))
    spots = load(P / 'proof/films.json')
    for spot in spots:
        film = R / '05-broadcast' / spot['file']
        assert film.stat().st_size > 100000 and film.with_suffix('.vtt').is_file()
        assert 30 * spot['duration'] == spot['frames'] and spot['true_peak_dbtp'] < -1
    assert len(spots) == 4
    with zipfile.ZipFile(R / 'Frog-Finance-Campaign.pptx') as doc:
        assert doc.testzip() is None and len([s for s in doc.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', s)]) == 19
    pdf_bytes = (D / 'Frog-Finance-No-01.pdf').read_bytes()
    assert pdf_bytes[:5] == b'%PDF-'
    pdf_pages = len(re.findall(rb'/Type\s*/Page\b', pdf_bytes))
    assert pdf_pages == 12, pdf_pages
    assert data['domain']['url'] == 'https://frogfinance.fun'
    return {
        'checks': 'pass',
        'domain': data['domain']['url'],
        'december_sales_matched': len(m),
        'office_sales': len(office),
        'six_gross_tez': spent(box) / 1000000,
        'peer_sales_matched': len(peers),
        'peer_dec_buyers': len({r['buyer'] for r in by_mo['12']}),
        'peer_dec_office_share_pct': round(100 * dec_off_mutez / dec_tez_mutez, 1),
        'same_op_flips': len(flips),
        'asks_below_200_sum_tez': int(sum(ask_vals[:15])),
        'dream_matches': len(db),
        'turf_matches': len(turf),
        'art_files_matched': len(works),
        'local_targets': targets(),
        'posts': 20,
        'films': 4,
        'print': 4,
        'mockups': 4,
        'display': 6,
        'pdf_pages': pdf_pages,
        'deck_slides': 19
    }

if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))

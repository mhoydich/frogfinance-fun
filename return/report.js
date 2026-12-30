'use strict';
const el = selector => document.querySelector(selector);
const labels = ['October', 'November', 'December'];
const modes = {
  all: 'Every matched objkt sale, including our purchases and both sides of immediate resales.',
  exclude: 'Remove purchases by the two Office Noun wallets. Immediate resales still count.',
  outside: 'Remove Office Noun purchases and any purchase resold in the same operation.',
  trim: 'Remove the busiest outside address in each month of the selection. Ties go to the first purchase by transfer order.'
};
const monthOf = row => Number(row.timestamp_utc.slice(5, 7)) - 10;
const group = rows => {
  const groups = new Map();
  for (const row of rows) {
    if (!groups.has(row.buyer)) groups.set(row.buyer, []);
    groups.get(row.buyer).push(row);
  }
  return Array.from(groups).sort((a, b) => b[1].length - a[1].length);
};
function shortlist(mode, chosen, month) {
  const eligible = purchases.filter(row => monthOf(row) === month &&
    (chosen === 'all' || row.collection === chosen) &&
    (mode === 'all' || !row.office) &&
    (mode === 'all' || mode === 'exclude' || !row.onward));
  const groups = group(eligible);
  if (mode === 'trim') groups.shift();
  return groups;
}
const picker = el('#set');
const search = new URLSearchParams(location.search);
const modesList = Array.from(el('#lenses').children);
let mode = Object.hasOwn(modes, search.get('view')) ? search.get('view') : 'outside';
let month = labels.indexOf(search.get('month'));
if (month < 0) month = 2;
picker.value = search.get('set') || 'all';
if (picker.selectedIndex < 0) picker.value = 'all';
function viewUrl() {
  const url = new URL(location.href);
  url.search = new URLSearchParams({view: mode, month: labels[month], set: picker.value});
  url.hash = '#ledger';
  return url;
}
function node(tag, text, cls) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function meter(n, max) {
  const wrap = node('span', undefined, 'meter');
  const fill = node('i');
  fill.style.width = (100 * n / Math.max(max, 1)) + '%';
  const track = node('span');
  track.append(fill);
  wrap.append(track, String(n));
  return wrap;
}
function receiptList(address, rows, prior) {
  const item = node('details');
  const summary = node('summary');
  const status = rows[0].office ? 'Office Noun' : rows.every(r => r.onward) ? 'Resold in operation'
    : prior.has(address) ? 'Returning' : month === 0 ? 'First sample' : 'Unseen earlier';
  const sets = [...new Set(rows.map(r => r.collection))].join(' · ');
  summary.append(node('span', '…' + address.slice(-6)), node('span', sets),
    node('b', status), node('span', rows.length + (rows.length === 1 ? ' purchase' : ' purchases')));
  const identifier = node('div', undefined, 'address');
  const link = node('a', address + ' ↗');
  link.href = 'https://tzkt.io/' + address;
  identifier.append(link);
  item.append(summary, identifier);
  for (const r of rows) {
    const row = node('div', undefined, 'receipt');
    const link = node('a', 'Receipt ↗');
    link.href = r.op;
    const stamp = r.timestamp_utc.slice(5,16).replace('T',' ') + ' UTC';
    const price = r.price_mutez ? Number(r.price_mutez) / 1e6 + ' tez' : r.unconverted_currency + ' · unpriced';
    row.append(node('span', stamp), node('span', r.collection + ' #' + r.token),
      node('span', price), node('span', r.table === 'offer_sale' ? 'Offer' : 'Listing'), link);
    item.append(row);
  }
  return item;
}
function render(updateUrl = false) {
  const chosen = picker.value;
  const groups = labels.map((_, i) => shortlist(mode, chosen, i));
  const counts = groups.map(g => g.reduce((sum, [,rows]) => sum + rows.length, 0));
  const addresses = groups.map(g => g.length);
  const prior = new Set(groups.slice(0, month).flatMap(g => g.map(([a]) => a)));
  for (const btn of modesList) btn.setAttribute('aria-pressed', btn.dataset.mode === mode);
  el('#definition').textContent = modes[mode] + ' Earlier activity uses the same filters. Each column has its own scale.';
  const months = el('#months');
  if (!months.children.length) labels.forEach((_,i) => {
    const btn = node('button', undefined, 'line');
    btn.addEventListener('click', () => { month = i; render(true); });
    months.append(btn);
  });
  labels.forEach((name, i) => {
    const btn = months.children[i];
    btn.setAttribute('aria-pressed', i === month);
    btn.setAttribute('aria-label', name + ', ' + counts[i] + ' purchases, ' + addresses[i] + ' buyer addresses');
    btn.replaceChildren(name.slice(0,3), meter(counts[i], Math.max(...counts)),
      meter(addresses[i], Math.max(...addresses)), node('span', i === month ? '↓' : '→'));
  });
  const list = groups[month];
  el('#selection').textContent = labels[month] + ' · ' + list.length + (list.length === 1 ? ' address' : ' addresses');
  el('#buyers').replaceChildren(...list.map(([a, rows]) => receiptList(a, rows, prior)));
  if (!list.length) el('#buyers').append(node('p','No purchases match this view.'));
  el('#interactive').hidden = false;
  el('#copy').textContent = 'Copy view link ↗';
  if (updateUrl && location.protocol !== 'file:') {
    const url = viewUrl();
    url.hash = location.hash;
    history.replaceState(null, '', url);
  }
}
modesList.forEach(btn => btn.addEventListener('click', () => { mode = btn.dataset.mode; render(true); }));
picker.addEventListener('change', () => render(true));
el('#copy').addEventListener('click', async event => {
  const url = viewUrl();
  const link = 'https://frogfinance.fun/return/' + url.search + url.hash;
  try {
    await navigator.clipboard.writeText(link);
    event.target.textContent = 'Link copied ✓';
  } catch { window.prompt('Copy this view', link); }
});
for (let i = 0; i < 64; i++) el('.tiles').append(node('span'));
render();
async function latest() {
  if (location.protocol === 'file:') return;
  try {
    const res = await fetch('../daily/return.json');
    if (!res.ok) return;
    const d = await res.json();
    if (d.schema !== 'frogfinance.return/v1' || ![d.addresses,d.returning,d.purchases,d.largest_count,d.multiple_sets].every(Number.isInteger)) return;
    const stamp = d.through_inclusive.slice(0,16).replace('T',' ') + ' UTC';
    const note = d.addresses ? 'outside addresses in the latest 28 days also bought in the previous 28. The busiest address made ' +
      d.largest_count + ' of ' + d.purchases + ' purchases. ' + d.multiple_sets + (d.multiple_sets === 1 ? ' address bought' : ' addresses bought') + ' across collections.' :
      'No outside purchases in the latest 28 days.';
    el('#rolling').replaceChildren(node('p','Through ' + stamp,'stamp'),
      node('strong', d.addresses ? d.returning + ' of ' + d.addresses : 'No buyers'), node('p', note));
  } catch { /* The dated JSON link stays available when fetch fails. */ }
}
latest();

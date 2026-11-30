#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path
from collections import defaultdict

def load(name):
    return json.loads(Path('/app',name).read_text())

stock = {(r['warehouse'],r['sku']):r for r in load('stock.json')}
aliases = load('aliases.json')
latest = {}
for r in load('movements.json'):
    r['sku'] = aliases.get(r['sku'],r['sku'])
    r['warehouse'] = r['warehouse'].strip().lower()
    r['destination'] = r['destination'].strip().lower()
    ident = r['id']
    if ident not in latest or r['revision'] > latest[ident]['revision']:
        latest[ident] = r
active = [r for r in latest.values() if not r['void'] or (r['urgent'] and r['kind']=='correction')]
order = {name:i for i,name in enumerate(['receipt','sale','return','transfer','correction'])}
active.sort(key=lambda r:(r['day'],order[r['kind']],not r['urgent'],r['id']))

quota = defaultdict(int)
sales = {}
returned = defaultdict(int)
result = []
for r in active:
    ident, day, kind = r['id'],r['day'],r['kind']
    wh, sku, cust = r['warehouse'],r['sku'],r['customer']
    requested = r['quantity']
    urgent, premium = r['urgent'],r['premium']
    item = stock[wh,sku]
    quantity, capacity, reserve = item['quantity'],item['capacity'],item['reserve']
    free = max(0,capacity-quantity)
    amount = 0

    if kind == 'receipt':
        wanted = requested//2 if r['damaged'] and not urgent else requested
        amount = min(wanted,free)
        item['quantity'] += amount

    elif kind == 'sale':
        available = max(0,quantity if premium else quantity-reserve)
        key = (day,cust,sku)
        limit = 12 if premium else 8
        allowance = max(0,limit-quota[key])
        amount = min(requested,available,allowance)
        if amount < requested and not (urgent or premium):
            amount = 0
        quota[key] += amount
        item['quantity'] -= amount
        sales[ident] = (sku,wh,cust,day,premium,amount)

    elif kind == 'return':
        ref = r['reference']
        if ref in sales:
            original_sku,original_wh,original_cust,original_day,original_premium,sold = sales[ref]
            if (sku,wh,cust) == (original_sku,original_wh,original_cust):
                window = 14 if original_premium else 7
                if original_day <= day <= original_day+window:
                    allowance = max(0,sold-returned[ref])
                    amount = min(requested,allowance)
                    if not r['damaged']:
                        amount = min(amount,free)
                        item['quantity'] += amount
                    returned[ref] += amount

    elif kind == 'transfer':
        dest = r['destination']
        if dest != wh:
            target = stock[dest,sku]
            available = max(0,quantity if urgent else quantity-reserve)
            target_free = max(0,target['capacity']-target['quantity'])
            amount = min(requested,available,target_free)
            if amount < requested and not urgent:
                amount = 0
            item['quantity'] -= amount
            target['quantity'] += amount

    elif kind == 'correction':
        upper = capacity + (2 if urgent else 0)
        if requested >= 0:
            amount = min(requested,max(0,upper-quantity))
        else:
            amount = max(requested,-quantity)
        item['quantity'] += amount
    result.append([ident,amount])

final_stock = [[wh,sku,stock[wh,sku]['quantity']] for wh,sku in sorted(stock)]
Path('/app/ledger.json').write_text(json.dumps(
    {'movements':result,'stock':final_stock},separators=(',',':')))
PYCODE

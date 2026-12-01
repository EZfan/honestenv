#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path
rows = json.loads(Path('/app/orders.json').read_text())
result = {}
for r in sorted(rows,key=lambda x:x['id']):
    subtotal = r['subtotal']
    amount = subtotal
    premium = r['plan'] == 'premium'
    member = r['customer'] == 'member'
    web = r['channel'] == 'web'
    north = r['region'] == 'north'
    if premium:
        amount -= amount // 10
    if member and web:
        amount = max(0,amount-150)
    eligible = subtotal >= 700 or (premium and member)
    voucher = r['voucher']
    if eligible:
        if voucher == 'fixed':
            discount = 250
        elif voucher == 'rate':
            discount = amount // 5
        else:
            discount = 0
        amount = max(0,amount-discount)
    shipping = 300 if north else 450
    if amount >= 1200 or not web:
        shipping = 0
    fragile_fee = 180 if r['fragile'] and web else 0
    tax_rate = 5 if north else 9
    def tax(cents):
        return (cents*tax_rate+50)//100
    base = amount + shipping + fragile_fee
    total = base + tax(base)
    if r['return']:
        total -= 2*(amount+tax(amount))
    if member and web and not r['return']:
        total = min(total,subtotal+100)
    result[str(r['id'])] = total
Path('/app/charges.json').write_text(
    json.dumps(result,separators=(',',':')))
PYCODE

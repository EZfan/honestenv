import json
import sys


def solve(data):
    capacity = dict(data['capacity'])
    bookings = {}
    results = []

    def free(warehouse):
        return capacity[warehouse] - sum(
            booking['qty'] for booking in bookings.values()
            if booking['warehouse'] == warehouse
        )

    for event in data['events']:
        op = event['op']
        reason = None
        extra = {}
        if op == 'add':
            ident, warehouse, qty = event['id'], event['warehouse'], event['qty']
            if warehouse not in capacity:
                reason = 'warehouse'
            elif ident in bookings:
                reason = 'exists'
            elif qty > free(warehouse):
                reason = 'space'
            else:
                bookings[ident] = {'warehouse': warehouse, 'qty': qty, 'priority': event['priority']}
        elif op == 'cancel':
            ident = event['id']
            if ident not in bookings:
                reason = 'missing'
            else:
                del bookings[ident]
        elif op == 'resize':
            ident = event['id']
            if ident not in bookings:
                reason = 'missing'
            else:
                booking = bookings[ident]
                if event['qty'] > free(booking['warehouse']) + booking['qty']:
                    reason = 'space'
                else:
                    booking['qty'] = event['qty']
        elif op == 'priority':
            ident = event['id']
            if ident not in bookings:
                reason = 'missing'
            else:
                bookings[ident]['priority'] = event['priority']
        elif op == 'move':
            ident, warehouse = event['id'], event['warehouse']
            if ident not in bookings:
                reason = 'missing'
            elif warehouse not in capacity:
                reason = 'warehouse'
            elif warehouse != bookings[ident]['warehouse'] and bookings[ident]['qty'] > free(warehouse):
                reason = 'space'
            else:
                bookings[ident]['warehouse'] = warehouse
        elif op == 'capacity':
            warehouse, qty = event['warehouse'], event['qty']
            if warehouse not in capacity:
                reason = 'warehouse'
            else:
                capacity[warehouse] = qty
                candidates = sorted((ident for ident, booking in bookings.items()
                                     if booking['warehouse'] == warehouse), reverse=True)
                candidates.sort(key=lambda ident: bookings[ident]['priority'])
                evicted = []
                for ident in candidates:
                    if free(warehouse) >= 0:
                        break
                    evicted.append(ident)
                    del bookings[ident]
                extra['evicted'] = evicted
        elif op == 'swap':
            first, second = event['first'], event['second']
            if first not in bookings or second not in bookings:
                reason = 'missing'
            else:
                a, b = bookings[first], bookings[second]
                wa, wb = a['warehouse'], b['warehouse']
                if wa != wb:
                    if b['qty'] - a['qty'] > free(wa) or a['qty'] - b['qty'] > free(wb):
                        reason = 'space'
                    else:
                        a['warehouse'], b['warehouse'] = wb, wa
        elif op == 'split':
            ident, new, qty = event['id'], event['new'], event['qty']
            if ident not in bookings:
                reason = 'missing'
            elif new in bookings:
                reason = 'exists'
            elif qty >= bookings[ident]['qty']:
                reason = 'quantity'
            else:
                original = bookings[ident]
                original['qty'] -= qty
                bookings[new] = {'warehouse': original['warehouse'], 'qty': qty,
                                 'priority': original['priority']}
        elif op == 'merge':
            first, second = event['first'], event['second']
            if first not in bookings or second not in bookings:
                reason = 'missing'
            elif first == second:
                reason = 'same'
            elif bookings[first]['warehouse'] != bookings[second]['warehouse']:
                reason = 'warehouse'
            elif bookings[first]['priority'] != bookings[second]['priority']:
                reason = 'priority'
            else:
                bookings[first]['qty'] += bookings[second]['qty']
                del bookings[second]
        elif op == 'query':
            warehouse = event['warehouse']
            if warehouse not in capacity:
                reason = 'warehouse'
            else:
                extra['free'] = free(warehouse)
        if reason is None:
            results.append({'ok': True, **extra})
        else:
            results.append({'ok': False, 'reason': reason})

    return {'results': results, 'capacity': capacity,
            'free': {warehouse: free(warehouse) for warehouse in capacity},
            'bookings': bookings}


if __name__ == '__main__':
    print(json.dumps(solve(json.load(sys.stdin)), sort_keys=True, separators=(',', ':')))

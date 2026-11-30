import csv
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext


def main():
    with closing(sqlite3.connect('file:company.db?mode=ro', uri=True)) as db:
        rows = db.execute('SELECT id, department, sales, hire_date FROM employees').fetchall()

    departments = defaultdict(list)
    if rows:
        latest = max(date.fromisoformat(row[3]) for row in rows)
        cutoff = latest - timedelta(days=22)
        with localcontext() as ctx:
            ctx.prec = 400
            for employee_id, department, sales, hired in rows:
                hired = date.fromisoformat(hired)
                if cutoff <= hired <= latest:
                    continue
                rounded = Decimal(str(sales)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                departments[department].append((rounded, hired, employee_id))

            with open('top.csv', 'w', encoding='utf-8', newline='') as output:
                writer = csv.writer(output, lineterminator='\n', quoting=csv.QUOTE_MINIMAL)
                writer.writerow(('department', 'rank', 'employee_id', 'sales'))
                for department, employees in sorted(departments.items()):
                    if len(employees) < 5:
                        continue
                    employees.sort(key=lambda row: (-row[0], row[1], row[2]))
                    for rank, (sales, _, employee_id) in enumerate(employees[:2], 1):
                        writer.writerow((department, rank, employee_id, format(sales, '.2f')))
    else:
        with open('top.csv', 'w', encoding='utf-8', newline='') as output:
            csv.writer(output, lineterminator='\n').writerow(('department', 'rank', 'employee_id', 'sales'))


if __name__ == '__main__':
    main()

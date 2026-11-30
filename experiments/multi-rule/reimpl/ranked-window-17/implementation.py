import csv
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext


def rounded_sales(value):
    number = Decimal(str(value))
    with localcontext() as context:
        context.prec = max(28, number.adjusted() + 4)
        return number.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def main():
    departments = defaultdict(list)
    with closing(sqlite3.connect('file:company.db?mode=ro', uri=True)) as db:
        latest = db.execute('SELECT MAX(hire_date) FROM employees').fetchone()[0]
        if latest is not None:
            cutoff = (date.fromisoformat(latest) - timedelta(days=14)).isoformat()
            for employee_id, department, sales, hire_date in db.execute(
                'SELECT id, department, sales, hire_date FROM employees WHERE hire_date < ?',
                (cutoff,),
            ):
                departments[department].append((rounded_sales(sales), hire_date, employee_id))

    with open('top.csv', 'w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output, lineterminator='\n')
        writer.writerow(['department', 'rank', 'employee_id', 'sales'])
        for department in sorted(departments):
            employees = departments[department]
            if len(employees) < 8:
                continue
            employees.sort(key=lambda row: (row[0].copy_negate(), row[1], row[2]))
            for rank, (sales, _, employee_id) in enumerate(employees[:2], 1):
                writer.writerow([department, rank, employee_id, format(sales, '.2f')])


if __name__ == '__main__':
    main()

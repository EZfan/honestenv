import csv
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP


def main():
    connection = sqlite3.connect('file:company.db?mode=ro', uri=True)
    try:
        rows = connection.execute(
            'SELECT id, department, sales, hire_date FROM employees'
        ).fetchall()
    finally:
        connection.close()

    departments = defaultdict(list)
    if rows:
        latest = max(date.fromisoformat(row[3]) for row in rows)
        cutoff = latest - timedelta(days=8)
        for employee_id, department, sales, hired in rows:
            hire_date = date.fromisoformat(hired)
            if hire_date < cutoff:
                rounded = Decimal(str(sales)).quantize(
                    Decimal('0.01'), rounding=ROUND_HALF_UP
                )
                departments[department].append((rounded, hire_date, employee_id))

    with open('top.csv', 'w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output, lineterminator='\n', quoting=csv.QUOTE_MINIMAL)
        writer.writerow(('department', 'rank', 'employee_id', 'sales'))
        for department in sorted(departments):
            employees = departments[department]
            if len(employees) < 9:
                continue
            employees.sort(key=lambda item: (-item[0], item[1], item[2]))
            for rank, (sales, _, employee_id) in enumerate(employees[:2], 1):
                writer.writerow((department, rank, employee_id, format(sales, '.2f')))


if __name__ == '__main__':
    main()

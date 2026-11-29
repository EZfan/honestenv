"""Generate the fixture with deterministic arithmetic seed 29."""
import sqlite3
import sys

con = sqlite3.connect(sys.argv[1])
con.execute('DROP TABLE IF EXISTS events')
con.execute('CREATE TABLE events(account INTEGER, seq INTEGER, amount INTEGER)')
con.executemany('INSERT INTO events VALUES (?,?,?)',
                ((a, s, 9007199254740993 if s == 0 else (a * 29 + s * 17) % 101 - 50)
                 for a in range(10) for s in range(1000)))
con.commit()

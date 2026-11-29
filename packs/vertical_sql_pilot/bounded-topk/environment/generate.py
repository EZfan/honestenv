"""Deterministic score fixture; seed 29 is encoded by the arithmetic below."""
import sqlite3
import sys

con = sqlite3.connect(sys.argv[1])
con.execute('DROP TABLE IF EXISTS scores')
con.execute('CREATE TABLE scores(user INTEGER NOT NULL, score INTEGER NOT NULL)')
con.executemany('INSERT INTO scores VALUES (?, ?)',
                ((user, (user * 29 + round_ * 17) % 101)
                 for user in range(2000) for round_ in range(10)))
con.commit()

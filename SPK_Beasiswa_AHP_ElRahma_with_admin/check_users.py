import sqlite3
from pprint import pprint

db = sqlite3.connect('data.db')
db.row_factory = sqlite3.Row
cur = db.cursor()
cur.execute("SELECT id, nim, nama, password FROM users LIMIT 100")
rows = cur.fetchall()
for r in rows:
    pw = r['password']
    is_hash = pw.startswith('pbkdf2:')
    print(f"id={r['id']}  nim={r['nim']}  nama={r['nama']}  is_hash={is_hash}")
    # print actual pw if you want (caution)
    print("  password:", pw)
print("Total:", len(rows))
db.close()

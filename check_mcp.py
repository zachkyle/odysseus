import sqlite3
conn = sqlite3.connect('/home/opc/odysseus/data/app.db')
cursor = conn.cursor()
cursor.execute('SELECT id, name, command, args, env FROM mcp_servers WHERE id IN ("jobhunt1", "granthunt1")')
for row in cursor.fetchall():
    print(f'ID: {row[0]}, Name: {row[1]}, Command: {row[2]}, Args: {row[3]}, Env: {row[4]}')
conn.close()
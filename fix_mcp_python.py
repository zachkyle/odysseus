import sqlite3
conn = sqlite3.connect('/home/opc/odysseus/data/app.db')
cursor = conn.cursor()

# Use the venv python
venv_python = "/home/opc/odysseus/venv/bin/python"

cursor.execute('UPDATE mcp_servers SET command = ? WHERE id IN ("jobhunt1", "granthunt1")', (venv_python,))
conn.commit()
conn.close()
print(f'Updated command to {venv_python}')
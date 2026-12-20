import sqlite3
import json
from datetime import datetime

conn = sqlite3.connect('/home/opc/odysseus/data/app.db')
cursor = conn.cursor()

job_hunter_env = json.dumps({
    "ODYSSEUS_BROWSER_PROFILE": "/home/opc/odysseus/data/browser-profile",
    "PLAYWRIGHT_BROWSERS_PATH": "/home/opc/.cache/ms-playwright"
})

grant_hunter_env = json.dumps({
    "ODYSSEUS_BROWSER_PROFILE": "/home/opc/odysseus/data/browser-profile",
    "GRANTS_DOWNLOAD_DIR": "/home/opc/odysseus/data/grants",
    "PLAYWRIGHT_BROWSERS_PATH": "/home/opc/.cache/ms-playwright"
})

cursor.execute('''
INSERT INTO mcp_servers (id, name, transport, command, args, env, is_enabled, created_at, updated_at)
VALUES 
(?, ?, ?, ?, ?, ?, ?, ?, ?),
(?, ?, ?, ?, ?, ?, ?, ?, ?)
''', (
    'jobhunt1', 'job-hunter', 'stdio', 'python',
    '["-m", "mcp_servers.job_hunter_server"]',
    job_hunter_env,
    1, datetime.now().isoformat(), datetime.now().isoformat(),
    'granthunt1', 'grant-hunter', 'stdio', 'python',
    '["-m", "mcp_servers.grant_hunter_server"]',
    grant_hunter_env,
    1, datetime.now().isoformat(), datetime.now().isoformat(),
))

conn.commit()
conn.close()
print('MCP servers registered')
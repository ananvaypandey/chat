import psycopg
from psycopg.rows import dict_row

conn = psycopg.connect(host='127.0.0.1', port=5432, dbname='voka', user='postgres', password='Anant@1174', row_factory=dict_row)
with conn.cursor() as cur:
    cur.execute('SELECT * FROM schema_migrations')
    print('Migrations:', cur.fetchall())
    cur.execute('SELECT * FROM users')
    print('users:', cur.fetchall())
    cur.execute('SELECT * FROM characters')
    print('characters:', cur.fetchall())
    cur.execute('SELECT * FROM conversations')
    print('conversations:', cur.fetchall())
    cur.execute('SELECT * FROM messages')
    print('messages:', len(cur.fetchall()))
    cur.execute('SELECT * FROM memories')
    print('memories:', cur.fetchall())
    cur.execute('SELECT * FROM emotion_events')
    print('emotion_events:', cur.fetchall())
    cur.execute("SELECT indexname FROM pg_indexes WHERE tablename='memories'")
    print('memories indexes:', cur.fetchall())
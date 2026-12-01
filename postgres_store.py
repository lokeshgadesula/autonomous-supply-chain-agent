import json
def persist_postgres(dsn,result):
    import psycopg
    with psycopg.connect(dsn) as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS plans (digest text PRIMARY KEY, payload jsonb NOT NULL)')
        conn.execute('INSERT INTO plans VALUES (%s,%s::jsonb) ON CONFLICT DO NOTHING',(result['digest'],json.dumps(result)))

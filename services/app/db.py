import psycopg
import redis

from .config import POSTGRES_DSN, REDIS_URL, SERVICE_NAME


def do_postgres_work():
    with psycopg.connect(POSTGRES_DSN, connect_timeout=2) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS events ("
                "id serial primary key, service text, "
                "ts timestamptz default now(), payload text)"
            )
            cur.execute(
                "INSERT INTO events (service, payload) VALUES (%s, %s)",
                (SERVICE_NAME, "checkout"),
            )
            cur.execute("SELECT count(*) FROM events")
            return cur.fetchone()[0]


def do_redis_work():
    client = redis.Redis.from_url(
        REDIS_URL, socket_connect_timeout=2, socket_timeout=2
    )
    return client.incr("checkout:counter")

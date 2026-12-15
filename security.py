"""Database-backed fixed-window limits and bounded request concurrency."""
import hashlib
import ipaddress
import math
import os
import time
import secrets
import threading
from contextlib import contextmanager, closing
from http.server import ThreadingHTTPServer


class RateLimited(Exception):
    def __init__(self, retry_after=60):
        self.retry_after = max(1, math.ceil(retry_after))
        super().__init__('Too many requests. Please try again later.')


POLICIES = {'RECOVERY': (5, 60), 'LOGIN': (30, 60), 'REGISTER': (10, 60), 'AI': (40, 60),
            'UPLOAD': (20, 60), 'WRITE': (120, 60), 'READ': (300, 60), 'VERIFY': (10, 60),'SECURITY':(5,60),'OAUTH':(10,60)}


def initialize(connection):
    for sql in (
        'CREATE TABLE IF NOT EXISTS security_counters (key TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires_at INTEGER NOT NULL)',
        'CREATE INDEX IF NOT EXISTS security_counter_expiry ON security_counters(expires_at)',
        'CREATE TABLE IF NOT EXISTS security_lock (name TEXT PRIMARY KEY, generation INTEGER NOT NULL)',
        "INSERT INTO security_lock(name,generation) VALUES('admission',0) ON CONFLICT(name) DO NOTHING",
        'CREATE TABLE IF NOT EXISTS security_leases (token TEXT PRIMARY KEY, resource TEXT NOT NULL, expires_at INTEGER NOT NULL)',
        'CREATE INDEX IF NOT EXISTS security_lease_expiry ON security_leases(expires_at)',
    ):
        connection.execute(sql)


def client_address(peer, forwarded=None):
    trusted = [ipaddress.ip_network(value.strip()) for value in
               os.getenv('CITYREPORT_TRUSTED_PROXIES', '').split(',') if value.strip()]
    address = ipaddress.ip_address(peer)
    if forwarded and any(address in network for network in trusted):
        values = forwarded.split(',')
        if len(values) > 20:
            raise RateLimited()
        try:
            for value in reversed(values):
                candidate = ipaddress.ip_address(value.strip())
                address = candidate
                if not any(candidate in network for network in trusted):
                    break
        except ValueError:
            raise RateLimited() from None
    return str(address)


def consume(connection, policy, identity, *, timestamp=None, limit=None, window=None):
    timestamp = time.time() if timestamp is None else timestamp
    default_limit, default_window = POLICIES[policy]
    limit = limit or max(1, int(os.getenv(f'CITYREPORT_RATE_{policy}', default_limit)))
    window = window or max(1, int(os.getenv('CITYREPORT_RATE_WINDOW', default_window)))
    bucket = int(timestamp // window)
    expiry = (bucket + 1) * window
    key = hashlib.sha256(f'{policy}:{identity}:{bucket}'.encode()).hexdigest()
    # A row lock serializes admission/capacity decisions across processes on PostgreSQL;
    # the UPDATE obtains the SQLite writer lock before checking the counter.
    connection.execute("UPDATE security_lock SET generation=generation+1 WHERE name='admission'")
    connection.execute('DELETE FROM security_counters WHERE key IN '
                       '(SELECT key FROM security_counters WHERE expires_at<=? LIMIT 200)', (int(timestamp),))
    row = connection.execute('SELECT hits FROM security_counters WHERE key=?', (key,)).fetchone()
    if row and row['hits'] >= limit:
        raise RateLimited(expiry - timestamp)
    if not row:
        if connection.execute('SELECT COUNT(*) FROM security_counters').fetchone()[0] >= 10000:
            raise RateLimited(expiry - timestamp)
        connection.execute('INSERT INTO security_counters(key,hits,expires_at) VALUES(?,1,?)', (key, expiry))
    else:
        connection.execute('UPDATE security_counters SET hits=hits+1 WHERE key=?', (key,))


@contextmanager
def expensive_operation(connect, resource='gemini', *, maximum=None, timestamp=None):
    maximum=max(1,int(os.getenv('CITYREPORT_AI_CONCURRENCY','2'))) if maximum is None else maximum
    now=int(time.time() if timestamp is None else timestamp)
    token=secrets.token_hex(24)
    with closing(connect()) as connection,connection:
        # Developer photo/provider checks also use this guard before app startup.
        initialize(connection)
        connection.execute("UPDATE security_lock SET generation=generation+1 WHERE name='admission'")
        connection.execute('DELETE FROM security_leases WHERE expires_at<=?',(now,))
        active=connection.execute('SELECT COUNT(*) FROM security_leases WHERE resource=?',(resource,)).fetchone()[0]
        if active>=maximum:
            raise RateLimited(2)
        connection.execute('INSERT INTO security_leases(token,resource,expires_at) VALUES(?,?,?)',(token,resource,now+240))
    try:
        yield
    finally:
        with closing(connect()) as connection,connection:
            connection.execute('DELETE FROM security_leases WHERE token=?',(token,))


class BoundedHTTPServer(ThreadingHTTPServer):
    """Reject overload before spawning another request thread."""
    daemon_threads=True

    def __init__(self,*args,**kwargs):
        self.slots=threading.BoundedSemaphore(max(2,min(64,int(os.getenv('CITYREPORT_HTTP_THREADS','16')))))
        super().__init__(*args,**kwargs)

    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            try:
                request.settimeout(1)
                request.sendall(b'HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nRetry-After: 1\r\nConnection: close\r\n\r\n')
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self,request,client_address):
        try:
            super().process_request_thread(request,client_address)
        finally:
            self.slots.release()

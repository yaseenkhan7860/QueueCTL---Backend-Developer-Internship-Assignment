import sqlite3
import json
import time
import os
from config import DB_PATH, DEFAULT_MAX_RETRIES, DEFAULT_BACKOFF_BASE

def get_db_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    if os.path.exists(DB_PATH):
        return

    conn = get_db_conn()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                command TEXT NOT NULL,
                state TEXT NOT NULL,
                attempts INTEGER NOT NULL,
                max_retries INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)
        conn.execute("INSERT INTO config (key, value) VALUES (?, ?)", 
                     ('max_retries', str(DEFAULT_MAX_RETRIES)))
        conn.execute("INSERT INTO config (key, value) VALUES (?, ?)", 
                     ('backoff_base', str(DEFAULT_BACKOFF_BASE)))
    conn.close()

def get_config_value(key):
    conn = get_db_conn()
    with conn:
        cur = conn.execute("SELECT value FROM config WHERE key = ?", (key,))
        row = cur.fetchone()
        return row['value'] if row else None

def set_config_value(key, value):
    conn = get_db_conn()
    with conn:
        conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", 
                     (key, str(value)))
    conn.close()

def enqueue_job(job_spec):
    conn = get_db_conn()
    now = time.strftime('%Y-%m-%dT%H:%M:%SZ')
    max_retries = int(get_config_value('max_retries'))
    
    job = {
        "id": job_spec.get('id'),
        "command": job_spec.get('command'),
        "state": "pending",
        "attempts": 0,
        "max_retries": job_spec.get('max_retries', max_retries),
        "created_at": now,
        "updated_at": now
    }
    
    if not job['id'] or not job['command']:
        raise ValueError("Job must have 'id' and 'command'")

    with conn:
        try:
            conn.execute("""
                INSERT INTO jobs (id, command, state, attempts, max_retries, created_at, updated_at)
                VALUES (:id, :command, :state, :attempts, :max_retries, :created_at, :updated_at)
            """, job)
        except sqlite3.IntegrityError as e:
            if 'UNIQUE constraint' in str(e):
                raise ValueError(f"Job with ID '{job['id']}' already exists")
            raise
    conn.close()
    return job['id']

def _get_atomic_job(query, now_str):
    conn = get_db_conn()
    job = None
    with conn:
        cur = conn.execute(query)
        job_id = cur.fetchone()
        
        if job_id:
            job_id = job_id[0]
            update_cur = conn.execute("""
                UPDATE jobs
                SET state = 'processing', updated_at = ?
                WHERE id = ? AND (state = 'pending' OR state = 'failed')
                RETURNING *
            """, (now_str, job_id))
            job = update_cur.fetchone()
    conn.close()
    return job

def get_next_job():
    init_db()
    now_str = time.strftime('%Y-%m-%dT%H:%M:%SZ')
    
    pending_query = "SELECT id FROM jobs WHERE state = 'pending' ORDER BY created_at LIMIT 1"
    job = _get_atomic_job(pending_query, now_str)
    
    if job:
        return dict(job)

    backoff_base = int(get_config_value('backoff_base'))
    
    conn = get_db_conn()
    with conn:
        cur = conn.execute("""
            SELECT id, updated_at, attempts FROM jobs WHERE state = 'failed'
            ORDER BY created_at
        """)
        failed_jobs = cur.fetchall()
    conn.close()
    
    now_epoch = int(time.time())
    for f_job in failed_jobs:
        updated_epoch = int(time.mktime(time.strptime(f_job['updated_at'], '%Y-%m-%dT%H:%M:%SZ')))
        delay = (backoff_base ** f_job['attempts'])
        
        if (now_epoch - updated_epoch) >= delay:
            retry_query = f"SELECT id FROM jobs WHERE id = '{f_job['id']}'"
            job = _get_atomic_job(retry_query, now_str)
            if job:
                return dict(job)
                
    return None

def update_job_state(job_id, state, attempts=None):
    conn = get_db_conn()
    now = time.strftime('%Y-%m-%dT%H:%M:%SZ')
    with conn:
        if attempts is None:
            conn.execute("""
                UPDATE jobs SET state = ?, updated_at = ? WHERE id = ?
            """, (state, now, job_id))
        else:
            conn.execute("""
                UPDATE jobs SET state = ?, attempts = ?, updated_at = ? WHERE id = ?
            """, (state, attempts, now, job_id))
    conn.close()

def get_jobs_by_state(state):
    conn = get_db_conn()
    with conn:
        cur = conn.execute("SELECT * FROM jobs WHERE state = ? ORDER BY created_at", (state,))
        jobs = [dict(row) for row in cur.fetchall()]
    conn.close()
    return jobs

def get_dlq_jobs():
    return get_jobs_by_state('dead')

def retry_dlq_job(job_id):
    conn = get_db_conn()
    now = time.strftime('%Y-%m-%dT%H:%M:%SZ')
    with conn:
        conn.execute("""
            UPDATE jobs 
            SET state = 'pending', attempts = 0, updated_at = ?
            WHERE id = ? AND state = 'dead'
        """, (now, job_id))
        count = conn.total_changes
    conn.close()
    return count > 0

def get_status_summary():
    conn = get_db_conn()
    with conn:
        cur = conn.execute("SELECT state, COUNT(*) as count FROM jobs GROUP BY state")
        summary = {row['state']: row['count'] for row in cur.fetchall()}
    conn.close()
    return summary
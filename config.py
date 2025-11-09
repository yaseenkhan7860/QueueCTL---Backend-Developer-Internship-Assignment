import os

DB_PATH = os.path.join(os.getcwd(), 'queue.db')
PID_FILE = os.path.join(os.getcwd(), 'workers.pid')
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_BASE = 2
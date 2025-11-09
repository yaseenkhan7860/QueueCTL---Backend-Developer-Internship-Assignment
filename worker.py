import os
import time
import subprocess
import signal
import sys
import queue_db

class GracefulExit(Exception):
    pass

def signal_handler(signum, frame):
    raise GracefulExit()

def run_job(job):
    try:
        result = subprocess.run(
            job['command'], 
            shell=True, 
            capture_output=True, 
            text=True, 
            timeout=300
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False
    except Exception:
        return False

def process_job(job):
    success = run_job(job)
    
    if success:
        queue_db.update_job_state(job['id'], 'completed')
        print(f"Worker {os.getpid()}: Completed job {job['id']}")
        return

    attempts = job['attempts'] + 1
    max_retries = job['max_retries']
    
    if attempts >= max_retries:
        queue_db.update_job_state(job['id'], 'dead', attempts)
        print(f"Worker {os.getpid()}: Moved job {job['id']} to DLQ")
    else:
        queue_db.update_job_state(job['id'], 'failed', attempts)
        print(f"Worker {os.getpid()}: Failed job {job['id']}, attempt {attempts}")

def run_worker():
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    print(f"Worker process {os.getpid()} started.")
    
    try:
        while True:
            job = queue_db.get_next_job()
            if job:
                process_job(job)
            else:
                time.sleep(1)
    except GracefulExit:
        print(f"Worker {os.getpid()} shutting down gracefully.")
        sys.exit(0)
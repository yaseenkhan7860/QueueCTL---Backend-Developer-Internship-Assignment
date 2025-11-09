import click
import json
import os
import signal
import sys
import time
import multiprocessing
import queue_db
import worker
from config import PID_FILE

def get_worker_pids():
    if not os.path.exists(PID_FILE):
        return []
    with open(PID_FILE, 'r') as f:
        pids = [int(pid) for pid in f.read().splitlines() if pid]
    
    active_pids = []
    for pid in pids:
        try:
            os.kill(pid, 0)
            active_pids.append(pid)
        except OSError:
            pass
            
    if len(active_pids) != len(pids):
        with open(PID_FILE, 'w') as f:
            for pid in active_pids:
                f.write(f"{pid}\n")
                
    return active_pids

def add_worker_pid(pid):
    with open(PID_FILE, 'a') as f:
        f.write(f"{pid}\n")

def clear_worker_pids():
    if os.path.exists(PID_FILE):
        os.remove(PID_FILE)

@click.group()
def cli():
    pass

@cli.command()
@click.argument('job_spec_json', required=False)
@click.option('--file', '-f', help='Read JSON from file instead of argument')
def enqueue(job_spec_json, file):
    queue_db.init_db()
    try:
        # Read from file if specified
        if file:
            if not os.path.exists(file):
                click.echo(f"Error: File not found: {file}", err=True)
                return
            with open(file, 'r') as f:
                job_spec_json = f.read().strip()
        # Read from stdin if no argument provided or if argument is '-'
        elif not job_spec_json or job_spec_json == '-':
            job_spec_json = sys.stdin.read().strip()
        else:
            # Strip any surrounding quotes that might have been added by the shell
            job_spec_json = job_spec_json.strip().strip('"').strip("'")
        
        # Try to fix common PowerShell issue where quotes are stripped
        # If JSON parsing fails and the string looks like it's missing quotes, try to fix it
        try:
            job_spec = json.loads(job_spec_json)
        except json.JSONDecodeError:
            # Check if this looks like JSON with missing quotes (PowerShell issue)
            # Pattern: {id:job1,command:echo Hello World} should be {"id":"job1","command":"echo Hello World"}
            if job_spec_json.startswith('{') and job_spec_json.endswith('}'):
                # Remove outer braces
                content = job_spec_json[1:-1].strip()
                # Split by comma, but be careful with values that might contain commas
                # Simple approach: split by ", " or "," and process each key:value pair
                parts = []
                current_part = ""
                depth = 0
                for char in content:
                    if char == '{' or char == '[':
                        depth += 1
                        current_part += char
                    elif char == '}' or char == ']':
                        depth -= 1
                        current_part += char
                    elif char == ',' and depth == 0:
                        parts.append(current_part.strip())
                        current_part = ""
                    else:
                        current_part += char
                if current_part:
                    parts.append(current_part.strip())
                
                # Reconstruct with quotes
                fixed_parts = []
                for part in parts:
                    if ':' in part:
                        key, value = part.split(':', 1)
                        key = key.strip()
                        value = value.strip()
                        # Remove any existing quotes and add new ones
                        key = key.strip('"\'')
                        value = value.strip('"\'')
                        fixed_parts.append(f'"{key}":"{value}"')
                
                if fixed_parts:
                    fixed_json = '{' + ','.join(fixed_parts) + '}'
                    try:
                        job_spec = json.loads(fixed_json)
                        job_spec_json = fixed_json  # Use fixed version for logging
                    except json.JSONDecodeError:
                        # If fixing didn't work, raise original error
                        raise
                else:
                    raise
            else:
                raise
        
        job_id = queue_db.enqueue_job(job_spec)
        click.echo(f"Job enqueued with ID: {job_id}")
    except json.JSONDecodeError as e:
        click.echo(f"Error: Invalid JSON format.", err=True)
        click.echo(f"Received: {repr(job_spec_json[:100])}", err=True)
        click.echo(f"JSON Error: {e}", err=True)
        click.echo("\nTip: On Windows PowerShell, try:", err=True)
        click.echo('  queuectl enqueue "{\\"id\\":\\"job1\\",\\"command\\":\\"echo Hello\\"}"', err=True)
        click.echo('  Or use: echo \'{"id":"job1","command":"echo Hello"}\' | queuectl enqueue', err=True)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
    except Exception as e:
        # Check if it's a database integrity error that we should handle better
        error_str = str(e)
        if 'UNIQUE constraint' in error_str:
            click.echo(f"Error: {error_str}", err=True)
        else:
            click.echo(f"An unexpected error occurred: {e}", err=True)

@cli.group()
def worker_cli():
    pass

@worker_cli.command()
@click.option('--count', default=1, help='Number of workers to start.')
def start(count):
    queue_db.init_db()
    for _ in range(count):
        p = multiprocessing.Process(target=worker.run_worker)
        p.start()
        add_worker_pid(p.pid)
    click.echo(f"Started {count} worker(s).")

@worker_cli.command()
def stop():
    pids = get_worker_pids()
    if not pids:
        click.echo("No active workers found.")
        return
        
    for pid in pids:
        try:
            os.kill(pid, signal.SIGINT)
            click.echo(f"Sent stop signal to worker {pid}")
        except OSError:
            click.echo(f"Worker {pid} already stopped.")
            
    clear_worker_pids()
    click.echo("All workers stopped.")

@cli.command()
def status():
    queue_db.init_db()
    summary = queue_db.get_status_summary()
    pids = get_worker_pids()
    
    click.echo("--- Job Status ---")
    click.echo(f"Pending:    {summary.get('pending', 0)}")
    click.echo(f"Processing: {summary.get('processing', 0)}")
    click.echo(f"Completed:  {summary.get('completed', 0)}")
    click.echo(f"Failed:     {summary.get('failed', 0)}")
    click.echo(f"Dead (DLQ): {summary.get('dead', 0)}")
    click.echo("\n--- Worker Status ---")
    click.echo(f"Active Workers: {len(pids)}")
    for pid in pids:
        click.echo(f"  - PID: {pid}")

@cli.command()
@click.option('--state', default='pending', type=click.Choice(['pending', 'processing', 'completed', 'failed', 'dead']), help='Job state to list.')
def list(state):
    queue_db.init_db()
    jobs = queue_db.get_jobs_by_state(state)
    if not jobs:
        click.echo(f"No jobs found with state '{state}'.")
        return
        
    for job in jobs:
        click.echo(json.dumps(job, indent=2))

@cli.group()
def dlq():
    pass

@dlq.command(name='list')
def dlq_list():
    queue_db.init_db()
    jobs = queue_db.get_dlq_jobs()
    if not jobs:
        click.echo("Dead Letter Queue is empty.")
        return
        
    for job in jobs:
        click.echo(json.dumps(job, indent=2))

@dlq.command()
@click.argument('job_id')
def retry(job_id):
    queue_db.init_db()
    if queue_db.retry_dlq_job(job_id):
        click.echo(f"Job {job_id} moved to 'pending' for retry.")
    else:
        click.echo(f"Error: Job {job_id} not found in DLQ.", err=True)

@cli.group()
def config():
    pass

@config.command()
@click.argument('key')
@click.argument('value')
def set(key, value):
    queue_db.init_db()
    if key not in ['max_retries', 'backoff_base']:
        click.echo(f"Error: Unknown config key '{key}'.", err=True)
        return
        
    queue_db.set_config_value(key, value)
    click.echo(f"Config updated: {key} = {value}")

@config.command()
@click.argument('key')
def get(key):
    queue_db.init_db()
    value = queue_db.get_config_value(key)
    if value:
        click.echo(f"{key} = {value}")
    else:
        click.echo(f"Error: Unknown config key '{key}'.", err=True)

cli.add_command(worker_cli, name='worker')
cli.add_command(dlq, name='dlq')
cli.add_command(config, name='config')

if __name__ == '__main__':
    cli()
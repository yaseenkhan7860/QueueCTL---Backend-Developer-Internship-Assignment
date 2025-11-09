QueueCTL - Background Job Queue System

Need to run a bunch of commands in the background? This tool lets you throw jobs into a queue and have workers process them automatically. Think of it like a to-do list for your computer - add tasks, start workers to handle them, and check on progress whenever you want.

1. Setup Instructions

What You'll Need:
- Python 3.7 or newer (pretty much any recent Python installation)
- pip (comes with Python by default, so you're probably good)

Getting Started:

Super simple setup - just three steps:

1. Grab all the files and put them in a folder
2. Open up your terminal (PowerShell works great, Command Prompt is fine too)
3. Run this one command:

PS C:\Users\moham\Desktop\flam assignment> pip install .

That's it! This installs the queuectl command so you can use it from anywhere. It's installed in "editable" mode, which is just a fancy way of saying if you change the code, the changes show up right away (no need to reinstall).

Make Sure It Worked:

Once it's installed, try running:

PS C:\Users\moham\Desktop\flam assignment> queuectl --help
Usage: queuectl [OPTIONS] COMMAND [ARGS]...

Options:
  --help  Show this message and exit.

Commands:
  config   Configuration management
  dlq      Dead Letter Queue management
  enqueue  Enqueue a new job
  list     List jobs by state
  status   Show queue status
  worker   Worker management

If you see this, you're all set!

2. Usage Examples

Adding Jobs

This is where the fun starts. You give each job an ID and tell it what command to run. Pretty straightforward.

Here's a simple one that just prints a message:

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"job1","command":"echo Hello World"}'
Job enqueued with ID: job1

Want a job to retry more times if it fails? Set a custom retry count:

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"job4","command":"exit 1", "max_retries": 5}'
Job enqueued with ID: job4

Oops, tried to add a job that already exists? No worries, you'll get a friendly error:

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"job1","command":"echo Hello World"}'
Error: Job with ID 'job1' already exists

You can also pipe JSON in if that's your thing:

PS C:\Users\moham\Desktop\flam assignment> echo '{"id":"stdin-test","command":"echo from stdin"}' | queuectl enqueue
Job enqueued with ID: stdin-test

Starting Workers

Workers are the guys that actually do the work. They grab jobs from the queue and run them. Need more speed? Start more workers.

One worker is fine for most stuff:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker start --count 1
Started 1 worker(s).

Got a lot of jobs? Fire up multiple workers:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker start --count 3
Started 3 worker(s).

They'll all work together and grab different jobs. Pretty neat, right?

Checking Status

Want to see what's going on? Just ask:

PS C:\Users\moham\Desktop\flam assignment> queuectl status
--- Job Status ---
Pending:    8
Processing: 0
Completed:  0
Failed:     0
Dead (DLQ): 0

--- Worker Status ---
Active Workers: 0

This tells you everything at a glance - how many jobs are waiting, being worked on, done, failed, or stuck in the dead letter queue.

Listing Jobs

Sometimes you want to see the actual jobs, not just the counts. Here's how:

See all the jobs waiting to be processed:

PS C:\Users\moham\Desktop\flam assignment> queuectl list --state pending
{
  "id": "job1",
  "command": "echo Hello World",
  "state": "pending",
  "attempts": 0,
  "max_retries": 3,
  "created_at": "2025-11-09T22:58:51Z",
  "updated_at": "2025-11-09T22:58:51Z"
}
{
  "id": "job2",
  "command": "ls /nonexistent-directory",
  "state": "pending",
  "attempts": 0,
  "max_retries": 3,
  "created_at": "2025-11-09T22:58:51Z",
  "updated_at": "2025-11-09T22:58:51Z"
}

Check what's done:

PS C:\Users\moham\Desktop\flam assignment> queuectl list --state completed

See what failed (but might retry):

PS C:\Users\moham\Desktop\flam assignment> queuectl list --state failed

Dead Letter Queue (DLQ)

Alright, so sometimes jobs just fail. And fail again. And fail some more. After they've tried enough times, they end up in the Dead Letter Queue - basically a "give up on this one" pile. You can check what's in there and manually retry stuff if you think it might work now.

See what's stuck:

PS C:\Users\moham\Desktop\flam assignment> queuectl dlq list
Dead Letter Queue is empty.

Found something in there that might work now? Give it another shot:

PS C:\Users\moham\Desktop\flam assignment> queuectl dlq retry job2
Job job2 moved to 'pending' for retry.

Configuration

You can tweak how the system behaves. Want jobs to retry more times? Change the default:

PS C:\Users\moham\Desktop\flam assignment> queuectl config set max_retries 5
Config updated: max_retries = 5

Check what it's set to:

PS C:\Users\moham\Desktop\flam assignment> queuectl config get max_retries
max_retries = 5

The backoff base controls how long jobs wait between retries. Higher number = longer waits. Default is 2, which means it waits 1 second, then 2, then 4, then 8... you get the idea.

PS C:\Users\moham\Desktop\flam assignment> queuectl config set backoff_base 2
Config updated: backoff_base = 2

Check the current backoff setting:

PS C:\Users\moham\Desktop\flam assignment> queuectl config get backoff_base
backoff_base = 2

Stopping Workers

When you're done, stop the workers. They'll finish whatever they're working on and then shut down nicely:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker stop
No active workers found.

If workers are actually running, you'll see:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker stop
Sent stop signal to worker 12345
All workers stopped.

3. Architecture Overview

How This Thing Works

Alright, let's get into the nerdy stuff. The system has three main pieces that work together:

1. The CLI (queuectl.py): This is what you talk to. It's built with Click (a Python library for making command-line tools). You type commands, it figures out what you want, and makes it happen.

2. The Database (queue_db.py): Everything gets saved in a SQLite database. Jobs, their status, settings - all of it. SQLite is nice because it's just a file, no fancy database server needed. It also makes sure two workers don't grab the same job (that would be awkward).

3. The Workers (worker.py): These are separate processes that do the actual work. Each worker runs in its own process, so they can all work at the same time without stepping on each other's toes.

Job Lifecycle - The Journey of a Job

Jobs go through different stages. Here's the happy path:

pending -> processing -> completed

Simple, right? But what if something goes wrong? Then it gets interesting:

pending -> processing -> failed -> (wait a bit) -> processing -> ...

The system waits a bit between retries (exponential backoff - it waits longer each time). After a job fails enough times:

pending -> ... -> failed (no more retries) -> dead (off to the DLQ)

Here's what each state means:
- pending: Just sitting there, waiting for someone to pick it up
- processing: A worker is currently running this job
- completed: Success! Job is done, everything worked
- failed: Job didn't work, but we'll try again (if we have retries left)
- dead: Job failed too many times, gave up, moved to the Dead Letter Queue

Data Persistence - Where Stuff Gets Saved

Everything lives in a SQLite database file called queue.db in your current folder. This is pretty handy because:
- Your jobs stick around even if you close the terminal
- You get a full history of what happened
- Settings are saved so you don't have to reconfigure every time
- No need to set up a database server - it's just a file

The database has two main tables:
- jobs: Holds all your jobs - their ID, what command to run, current state, how many times they've tried, etc.
- config: Stores system settings like how many retries to do and how long to wait between them

Worker Logic - How Workers Do Their Thing

Workers are pretty simple. They just keep checking for work:

1. First, they look for pending jobs (the easy ones)
2. If there aren't any, they check for failed jobs that are ready to retry (based on how long it's been)
3. When they find a job, they immediately mark it as "processing" so no other worker grabs it
4. They run the command
5. Based on what happens:
   - If it works: mark it as "completed", we're done
   - If it fails: bump the attempt counter, mark as "failed" (or "dead" if we're out of retries)

The retry system uses exponential backoff. Basically, it waits longer each time:
- First retry: wait 1 second (2^0)
- Second retry: wait 2 seconds (2^1)
- Third retry: wait 4 seconds (2^2)
- Fourth retry: wait 8 seconds (2^3)
- And so on...

By default, jobs get 3 retries and the backoff base is 2. You can change both of these settings.

4. Assumptions & Trade-offs

Let's be honest about what this tool is good at and what it's not.

Database Choice:

We went with SQLite because it's dead simple. No database server to set up, no configuration, it just works. The trade-off? It's not built for hundreds of workers hammering it at the same time. If you need that kind of scale, you probably want something fancier like PostgreSQL or Redis. For most use cases though, SQLite is perfect.

Worker Management:

Workers are tracked using a simple file that stores their process IDs. It's not fancy, but it works. The downside? If a worker crashes weirdly, the PID file might get a bit messy. Usually it's fine, but if things get weird, you might need to clean it up manually.

Job Execution:

Jobs run in a shell, which means you can run basically any command. That's powerful, but also means you need to be careful. Don't run commands from people you don't trust - they could do anything. Think of it like giving someone access to your terminal.

Concurrency:

The system makes sure two workers can't grab the same job (using database transactions). SQLite handles this pretty well for moderate workloads. But if you're trying to run hundreds of workers all hitting the database at once, SQLite might start to struggle. Again, for normal use cases, it's totally fine.

Error Handling:

When jobs fail, they get retried automatically. If they fail too many times, they go to the DLQ where you can check them out. There's no automatic processing of DLQ jobs - you have to manually decide what to do with them. This is actually probably what you want - sometimes you need a human to look at what went wrong.

Configuration:

Settings are stored in the database and apply to all new jobs. Individual jobs can override the max_retries setting if they want. One thing to know: changing the config doesn't affect jobs that are already in the queue - only new jobs use the new settings.

5. Testing Instructions

Want to make sure everything works? Here are some tests you can run.

Basic Functionality Test

Let's start simple - add a job and see if it gets processed:

1. Add a job that should work:

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"test-ok","command":"echo TEST_OK"}'
Job enqueued with ID: test-ok

2. Make sure it showed up:

PS C:\Users\moham\Desktop\flam assignment> queuectl status
--- Job Status ---
Pending:    1
Processing: 0
Completed:  0
Failed:     0
Dead (DLQ): 0

--- Worker Status ---
Active Workers: 0

Good, it's there and waiting.

3. Start a worker to process it:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker start --count 1
Started 1 worker(s).

4. Give it a few seconds, then check again:

PS C:\Users\moham\Desktop\flam assignment> queuectl status
--- Job Status ---
Pending:    0
Processing: 0
Completed:  1
Failed:     0
Dead (DLQ): 0

Perfect! The job moved from pending to completed.

5. Verify it's actually completed:

PS C:\Users\moham\Desktop\flam assignment> queuectl list --state completed
{
  "id": "test-ok",
  "command": "echo TEST_OK",
  "state": "completed",
  "attempts": 1,
  "max_retries": 3,
  "created_at": "2025-11-09T23:15:00Z",
  "updated_at": "2025-11-09T23:15:01Z"
}

6. Clean up - stop the worker:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker stop
Sent stop signal to worker 12345
All workers stopped.

Retry and DLQ Test

Now let's see what happens when things go wrong:

1. Set up the retry settings:

PS C:\Users\moham\Desktop\flam assignment> queuectl config set max_retries 3
Config updated: max_retries = 3

PS C:\Users\moham\Desktop\flam assignment> queuectl config set backoff_base 2
Config updated: backoff_base = 2

2. Add a job that's going to fail (exit 1 always fails):

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"test-fail","command":"exit 1"}'
Job enqueued with ID: test-fail

3. Start a worker:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker start --count 1
Started 1 worker(s).

4. Check right away - it should fail quickly:

PS C:\Users\moham\Desktop\flam assignment> queuectl status
--- Job Status ---
Pending:    0
Processing: 0
Completed:  0
Failed:     1
Dead (DLQ): 0

Yep, it failed. But it's not in the DLQ yet - it'll retry.

5. Wait for the retries to happen. With backoff_base 2, it waits 1s, then 2s, then 4s. So give it at least 10 seconds:

PS C:\Users\moham\Desktop\flam assignment> timeout /t 10 /nobreak

6. Check again - after 3 failed attempts, it should be in the DLQ:

PS C:\Users\moham\Desktop\flam assignment> queuectl status
--- Job Status ---
Pending:    0
Processing: 0
Completed:  0
Failed:     0
Dead (DLQ): 1

There it is - moved to the DLQ like we expected.

7. See what's in the DLQ:

PS C:\Users\moham\Desktop\flam assignment> queuectl dlq list
{
  "id": "test-fail",
  "command": "exit 1",
  "state": "dead",
  "attempts": 3,
  "max_retries": 3,
  "created_at": "2025-11-09T23:20:00Z",
  "updated_at": "2025-11-09T23:20:07Z"
}

8. Want to give it another shot? Retry it:

PS C:\Users\moham\Desktop\flam assignment> queuectl dlq retry test-fail
Job test-fail moved to 'pending' for retry.

9. Stop the worker:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker stop
Sent stop signal to worker 12345
All workers stopped.

Multiple Workers Test

Last test - make sure multiple workers can work together without stepping on each other:

1. Add a few jobs:

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"job-a","command":"echo Job A"}'
Job enqueued with ID: job-a

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"job-b","command":"echo Job B"}'
Job enqueued with ID: job-b

PS C:\Users\moham\Desktop\flam assignment> queuectl enqueue '{"id":"job-c","command":"echo Job C"}'
Job enqueued with ID: job-c

2. Start three workers:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker start --count 3
Started 3 worker(s).

3. Check the status - all three jobs should get processed:

PS C:\Users\moham\Desktop\flam assignment> queuectl status
--- Job Status ---
Pending:    0
Processing: 0
Completed:  3
Failed:     0
Dead (DLQ): 0

--- Worker Status ---
Active Workers: 3
  - PID: 12345
  - PID: 12346
  - PID: 12347

Nice! All three workers are running and all three jobs got done.

4. Stop all the workers:

PS C:\Users\moham\Desktop\flam assignment> queuectl worker stop
Sent stop signal to worker 12345
Sent stop signal to worker 12346
Sent stop signal to worker 12347
All workers stopped.

That's it! If all these tests pass, you're good to go.

A Few Things to Remember

- Jobs are saved in queue.db (it's just a SQLite file, so you can even peek at it if you're curious)
- Worker process IDs are stored in workers.pid
- Commands run in a shell - be smart about what you run
- The system makes sure workers don't grab the same job (using database locks)
- Jobs stick around even after you close your terminal or restart your computer (thanks to the database)

That's about it! Have fun queueing up those jobs.

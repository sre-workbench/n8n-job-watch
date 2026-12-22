# Incident: a quarter of the jobs were not scored

**Impact:** in the first run on real boards, 6 of 24 jobs got no score. Sending was still off, so no
alerts were lost. Failed jobs are never marked as handled, so they would have been tried again.

## What happened

The daily summary reported "6 job(s) not scored". A comparison with the Python version showed that the
18 other scores were identical, so the scoring itself was right. The same 6 jobs scored normally in
Python.

## Cause

The HTTP step was set to a batch size of 1, and I read that as "one request at a time". It is not. In n8n
the batch size only matters together with a waiting time between batches. With a waiting time of 0, all 24
requests started at once.

The model server handles one request at a time, so the rest waited in its queue. The 300-second timeout
also counts the time spent waiting. After 18 jobs of about 16 seconds each, the last 6 reached the limit.

## Why the tests missed it

The fake model in my tests answered at once, so there was never a queue.

## Fix

- Jobs now go through a loop, so the next request starts only after the previous answer.
- The summary now includes the reason for a failed score, not only the number.
- I repeated the test with a slow fake model and a short timeout. The old version failed in the same way,
  and the new version scored every job that got a valid answer.

## Lessons

1. A fake service should also copy the speed of the real one, not only its answers.
2. "Not marked as done until it is done" turned a bug into a delay instead of lost data.
3. Comparing with a simple reference version showed quickly which part was fine and which was not.

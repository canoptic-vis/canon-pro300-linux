#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Send a finished job file through the canonpro300 backend and log what the
printer does with it (job progress, sheet state, errors) until it is idle.

Usage: print_watch.py HOST JOB.bin
Exit status: 0 if the printer finished with no error items, 1 otherwise.
"""
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from canonpro300 import ivec  # noqa: E402

host, job = sys.argv[1], sys.argv[2]
t0 = time.time()
errors, seen_job, done = [], [False], threading.Event()


def poll():
    last = None
    while not done.is_set():
        try:
            with ivec.Chmp(host, timeout=8) as c:
                raw = c.command(ivec.get_status()).raw.decode("utf-8", "replace")
            status = re.search(r"<ivec:status>([^<]*)", raw).group(1)
            items = [(s, int(v)) for v, s in re.findall(
                r"<ivec:severity>(\d+)</ivec:severity>\s*<ivec:summary>([^<]*)", raw)]
            f = lambda tag: (re.search(r"<ivec:%s>([^<]*)" % tag, raw) or [None, ""])[1]
            line = "%-10s %-9s sheet=%-9s pages=%s %s" % (
                status, f("state"), f("sheet_status"), f("complete_impression"),
                ",".join(s for s, _ in items))
            if f("state"):
                seen_job[0] = True
            for s, sev in items:
                if sev <= 10 and s not in errors:
                    errors.append(s)
        except Exception as e:  # keep polling through transient failures
            line = "poll error: %s" % e
        if line != last:
            print("  %5.1fs  %s" % (time.time() - t0, line), flush=True)
            last = line
        time.sleep(2)


th = threading.Thread(target=poll, daemon=True)
th.start()
env = dict(os.environ, DEVICE_URI="canonpro300://" + host, PRO300_LIBDIR=os.path.join(ROOT, "src"))
p = subprocess.run([sys.executable, os.path.join(ROOT, "src/backend/canonpro300"), "1", "test", "job", "1", "", job],
                   env=env, capture_output=True, text=True, timeout=1800)
time.sleep(3)
done.set()
th.join(5)
for l in p.stderr.splitlines():
    if l.startswith(("ERROR", "INFO: Printer reports")):
        print("  backend: " + l)
ok = p.returncode == 0 and seen_job[0] and not errors
print("  result: %s (backend rc %d%s)" % ("OK" if ok else "PROBLEM", p.returncode,
      ", errors: " + ",".join(errors) if errors else ""))
sys.exit(0 if ok else 1)

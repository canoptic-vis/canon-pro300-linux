#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Probe whether the PRO-300 answers IVEC commands on the raw 9100 channel.

Sends StartJob (bidi as given) and optional SetConfiguration settings, reads
whatever comes back after each command, then CancelJob + EndJob.  No SendData,
so nothing is printed.  Also polls CHMP status afterwards to confirm the job
was cleared.

Usage: raw_probe.py HOST BIDI [key=value ...]
"""
import os
import socket
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canonpro300 import ivec  # noqa: E402
from dryrun_config import coerce  # noqa: E402


def drain(s, wait):
    s.settimeout(wait)
    out = b""
    try:
        while True:
            d = s.recv(65536)
            if not d:
                break
            out += d
            s.settimeout(0.5)
    except socket.timeout:
        pass
    return out


def main():
    host, bidi = sys.argv[1], sys.argv[2]
    kw = dict((k, coerce(k, v)) for k, v in (a.split("=", 1) for a in sys.argv[3:]))
    start = ivec.start_job().replace(b"<ivec:bidi>0</ivec:bidi>", f"<ivec:bidi>{bidi}</ivec:bidi>".encode())
    steps = [("StartJob", start), ("SetJobConfiguration", ivec.set_job_configuration())]
    if kw:
        steps.append(("SetConfiguration", ivec.set_configuration(ivec.PrintSettings(**kw))))
    s = socket.create_connection((host, ivec.RAW_PORT), timeout=10)
    try:
        for name, cmd in steps:
            s.sendall(cmd)
            got = drain(s, 3)
            print(f"{name:20} sent {len(cmd)} bytes, got {len(got)} back")
            if got:
                print(got.decode("utf-8", "replace")[:1500])
            with ivec.Chmp(host) as c:
                r = c.command(ivec.get_status())
                st = ivec.Status.from_response(r)
                raw = r.raw.decode("utf-8", "replace")
                import re
                ji = re.search(r"<ivec:jobinfo.*?</ivec:jobinfo>|<ivec:jobinfo/>", raw, re.S)
                print(f"   status: {st.status}/{st.detail} jobinfo: {ji.group(0) if ji else None}")
    finally:
        s.sendall(ivec.cancel_job() + ivec.end_job())
        got = drain(s, 3)
        print(f"{'CancelJob+EndJob':20} got {len(got)} back {got[:300]!r}")
        s.close()
    time.sleep(1)
    with ivec.Chmp(host) as c:
        st = ivec.Status.from_response(c.command(ivec.get_status()))
        print("status after:", st.status, st.detail, st.jobs)


if __name__ == "__main__":
    main()

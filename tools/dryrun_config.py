#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate SetConfiguration settings against the live printer without printing.

Sends StartJob -> SetJobConfiguration -> SetConfiguration on the CHMP control
channel, prints each response, then always sends CancelJob.  No SendData is
sent, so no paper moves.

Usage: dryrun_config.py HOST [key=value ...]   (keys are PrintSettings fields)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from canonpro300 import ivec  # noqa: E402


def coerce(k, v):
    if k in ("borderless", "print_keep_black", "grayscale_through"):
        return v.lower() in ("1", "on", "true", "yes")
    if k == "borderless_extension":
        return int(v)
    if k == "color_adjustment":
        return {a: int(b) for a, b in (p.split(":") for p in v.split(","))}
    return v


def main():
    host = sys.argv[1]
    kw = {}
    for arg in sys.argv[2:]:
        k, v = arg.split("=", 1)
        kw[k] = coerce(k, v)
    s = ivec.PrintSettings(**kw)
    with ivec.Chmp(host, path=os.environ.get("CHMP_PATH", ivec.CHMP_CONTROL)) as c:
        try:
            for name, cmd in (("StartJob", ivec.start_job()),
                              ("SetJobConfiguration", ivec.set_job_configuration()),
                              ("SetConfiguration", ivec.set_configuration(s))):
                r = c.command(cmd)
                print(f"{name:20} -> {r.operation} {r.response} {r.detail}")
                if name == "SetConfiguration" or not r.ok:
                    print(r.raw.decode("utf-8", "replace"))
                if not r.ok:
                    break
        finally:
            r = c.command(ivec.cancel_job())
            print(f"{'CancelJob':20} -> {r.operation} {r.response} {r.detail}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
throughput_logging_v2.py -- 1 Hz throughput logging.

Replaces the per-sample `iperf3 -t 1` respawn loop with ONE long-lived iperf3
client whose 1-second interval reports are read as they stream. Same
measurement (--bidir), same server, just an actual 1 Hz instead of 0.2-0.4 Hz.

    python3 throughput_logging_v2.py -s 129.237.161.212 -p 5201 -tag 5g
    python3 throughput_logging_v2.py -s 129.237.161.212 -p 5202 -tag 4g
    python3 throughput_logging_v2.py -s 129.237.161.212 -p 5203 -tag starlink

The server must already be running one instance per port:  iperf3 -s -p 5201
"""

import argparse
import csv
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime

# [  5][TX-C]   3.00-4.00   sec  1.44 MBytes  12.0 Mbits/sec    1   55.6 KBytes
# [  7][RX-C]   3.00-4.00   sec  2.86 MBytes  24.0 Mbits/sec
INTERVAL = re.compile(
    r"\[\s*\d+\]\[(TX-C|RX-C)\]\s+[\d.]+-([\d.]+)\s+sec\s+"
    r"[\d.]+\s+\w*Bytes\s+([\d.]+)\s+Mbits/sec(.*)$"
)

running = True


def stop(signum, frame):
    global running
    running = False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-s", "--server", default="129.237.161.212")
    p.add_argument("-p", "--port", type=int, required=True,
                   help="one per modem: 5201/5202/5203")
    p.add_argument("-tag", "--tag", required=True,
                   choices=["4g", "5g", "starlink"], help="which modem")
    p.add_argument("--outdir", default=".")
    p.add_argument("--bitrate", help="cap offered load, e.g. 25M, to protect a metered SIM")
    a = p.parse_args()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    os.makedirs(a.outdir, exist_ok=True)

    tag = {"4g": "4G", "5g": "5G", "starlink": "SL"}[a.tag]
    # one pair of files per run, stamped with the start time, so re-running
    # never overwrites a previous flight and all three modems can be copied
    # into one folder without clobbering each other
    stamp = datetime.now().strftime("%d_%m_%y_%H%M%S")
    csv_path = os.path.join(a.outdir, f"iperf3_data_{stamp}_{tag}.csv")
    raw_path = os.path.join(a.outdir, f"iperf3_log_{stamp}_{tag}.txt")
    out = open(csv_path, "a", newline="", buffering=1)
    w = csv.writer(out)
    w.writerow(["unix_time", "Date", "Time", "link", "UL_Mbps", "DL_Mbps"])
    raw = open(raw_path, "a", buffering=1)

    cmd = ["iperf3", "-c", a.server, "-p", str(a.port),
           "-f", "m", "-i", "1", "-t", "86400", "--forceflush", "--bidir"]
    if a.bitrate:
        cmd += ["-b", a.bitrate]

    print(f"logging {tag}: {a.server}:{a.port} -> {csv_path}  (ctrl-C to stop)", flush=True)

    # Every row in the CSV is something iperf3 actually reported. Seconds with
    # no measurement are simply absent -- the gap in unix_time shows them.
    # This logger does not invent rows.
    def emit(ts, ul, dl):
        d = datetime.fromtimestamp(ts)
        w.writerow([f"{ts:.3f}", d.strftime("%Y/%b/%d"), d.strftime("%H:%M:%S.%f")[:-3],
                    tag, f"{ul:.3f}", f"{dl:.3f}"])

    while running:
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True, bufsize=1)
        except FileNotFoundError:
            sys.exit("iperf3 not found on PATH")

        t0, pending, n, err = time.time(), {}, 0, ""
        for line in proc.stdout:
            if not running:
                proc.terminate()
                break
            raw.write(line)
            if "iperf3:" in line:
                err = line.strip()
            m = INTERVAL.match(line.strip())
            if not m or "sender" in m.group(4) or "receiver" in m.group(4):
                continue
            role, end, rate = m.group(1), m.group(2), float(m.group(3))
            slot = pending.setdefault(end, {})
            slot["ul" if role == "TX-C" else "dl"] = rate
            if "ul" in slot and "dl" in slot:
                emit(t0 + float(end), slot["ul"], slot["dl"])
                pending.pop(end)
                n += 1

        proc.wait()
        if not running:
            break
        # died instantly with nothing logged = wrong port / no server / port
        # already in use by another Pi. Say so rather than retrying in silence.
        if n == 0 and time.time() - t0 < 2:
            print(f"[{datetime.now():%H:%M:%S}] {a.server}:{a.port} -- "
                  f"{err or 'connection failed'}", flush=True)
        time.sleep(1)

    out.close()
    raw.close()
    print(f"\nstopped. {csv_path}", flush=True)


if __name__ == "__main__":
    main()

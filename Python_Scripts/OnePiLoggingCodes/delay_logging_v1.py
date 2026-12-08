#!/usr/bin/env python3
"""
delay_logging_v1.py -- RTT logging at a fixed rate.

Times a TCP connect() to a port on the server. connect() returns when the
SYN/ACK (or RST) arrives, so the elapsed time is one round trip. No root, no
password, and nothing needs to be listening on the port -- a closed but
firewall-allowed port answers with RST, which times just as well.

    python3 delay_logging_v1.py -p 5202 -tag 5g
    python3 delay_logging_v1.py -p 5202 -tag 5g --rate 5

All three modems on ONE Pi at the same time: add --bind <Pi address on that
modem's interface>, with the Pi's policy routing (one table per modem).

    python3 delay_logging_v1.py -p 5202 -tag 5g --bind 192.168.168.250

Every row is a probe that was actually sent. Nothing is invented.

NOTE ON RATE: each probe blocks until its reply arrives, so the achievable
rate is capped at 1/RTT. At 180 ms RTT that is ~5.5 probes/sec no matter what
--rate says.
"""

import argparse
import csv
import os
import signal
import socket
import struct
import time
from datetime import datetime

running = True


def stop(signum, frame):
    global running
    running = False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-s", "--server", default="129.237.161.212")
    p.add_argument("-p", "--port", type=int, required=True,
                   help="a firewall-allowed port on the server, e.g. 5202")
    p.add_argument("-tag", "--tag", required=True,
                   choices=["4g", "5g", "starlink"], help="which modem")
    p.add_argument("--rate", type=float, default=1.0, help="probes per second")
    p.add_argument("--timeout", type=float, default=2.0, help="loss threshold (s)")
    p.add_argument("--outdir", default=".")
    p.add_argument("--bind", help="local source address (Pi's IP on this modem's "
                                  "interface); needed when several modems share one Pi")
    a = p.parse_args()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    os.makedirs(a.outdir, exist_ok=True)

    tag = {"4g": "4G", "5g": "5G", "starlink": "SL"}[a.tag]
    stamp = datetime.now().strftime("%d_%m_%y_%H%M%S")
    path = os.path.join(a.outdir, f"delay_data_{stamp}_{tag}.csv")
    f = open(path, "a", newline="", buffering=1)
    w = csv.writer(f)
    w.writerow(["unix_time", "Date", "Time", "link", "seq", "rtt_ms", "lost"])

    via = f" from {a.bind}" if a.bind else ""
    print(f"{tag}: {a.server}:{a.port}{via} @ {a.rate} Hz -> {path}   (ctrl-C to stop)",
          flush=True)

    def emit(ts, seq, rtt_ms, lost):
        d = datetime.fromtimestamp(ts)
        w.writerow([f"{ts:.6f}", d.strftime("%Y/%b/%d"),
                    d.strftime("%H:%M:%S.%f")[:-3], tag, seq,
                    "" if rtt_ms is None else f"{rtt_ms:.3f}", int(lost)])

    interval = 1.0 / a.rate
    seq = 0
    next_t = time.time()

    while running:
        seq += 1
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(a.timeout)
        # SO_LINGER 0 -> close sends RST, so we don't pile up TIME_WAIT sockets
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        bound = True
        if a.bind:
            # source address picks the policy-routing table -> this modem
            try:
                s.bind((a.bind, 0))
            except OSError:
                bound = False     # address gone (cable pulled): no probe possible
        t0 = time.time()
        try:
            if not bound:
                emit(t0, seq, None, 1)
            else:
                s.connect((a.server, a.port))
                t1 = time.time()
                emit(t1, seq, (t1 - t0) * 1000.0, 0)
        except ConnectionRefusedError:
            # an RST (closed port) came back from the server: a valid round trip
            t1 = time.time()
            emit(t1, seq, (t1 - t0) * 1000.0, 0)
        except OSError:
            # timeout, or an instant local error such as "network unreachable"
            # (modem link down). Neither is a round trip, so both are loss.
            emit(time.time(), seq, None, 1)
        finally:
            s.close()

        next_t += interval
        rest = next_t - time.time()
        if rest > 0:
            time.sleep(rest)
        else:
            next_t = time.time()      # fell behind; resync rather than spiral

    f.close()
    print(f"\nstopped. {path}", flush=True)


if __name__ == "__main__":
    main()

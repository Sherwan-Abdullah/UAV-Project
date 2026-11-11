# UAV AirScope – Logging Codes

Logs throughput, delay and RAN/GPS for the 4G, 5G and Starlink links.

## Files

| File | What it logs | Links |
|---|---|---|
| `throughput_logging_v1.py` | UL/DL throughput (iperf3, bidirectional), 1 row per second | 4G, 5G, Starlink |
| `delay_logging_v1.py` | Round-trip delay, 1 probe per second | 4G, 5G, Starlink |
| `RAN_logging_v1.py` | Modem RAN metrics + GPS (via modem telnet) | 4G, 5G |

## Requirements

- Python 3
- `iperf3` installed on the Pi
- An iperf3 server running on `129.237.161.212` for each throughput port, e.g. `iperf3 -s -p 5201 -D`
- The Pi's clock synced before logging (`timedatectl` → `System clock synchronized: yes`)
- Each link's traffic routed through its own modem

## Output folder

Each link writes to its own folder (`D=...`). Change `flight1` for every new flight. The folders are created automatically.

## 5G (modem 192.168.168.1, ports 5201 / 5202)

```bash
D=logs/flight1/5g
python3 throughput_logging_v1.py -p 5201 -tag 5g --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 5202 -tag 5g --rate 1 --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 5g -ip 192.168.168.1 -o $D > /dev/null 2>&1 &
```

## 4G (modem 192.168.169.1, ports 6201 / 6202)

```bash
D=logs/flight1/4g
python3 throughput_logging_v1.py -p 6201 -tag 4g --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 6202 -tag 4g --rate 1 --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 4g -ip 192.168.169.1 -o $D > /dev/null 2>&1 &
```

## Starlink (ports 7201 / 7202, no RAN logging)

```bash
D=logs/flight1/starlink
python3 throughput_logging_v1.py -p 7201 -tag starlink --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 7202 -tag starlink --rate 1 --outdir $D > /dev/null 2>&1 &
```

## Check they are running

```bash
pgrep -af logging
```

## Stop

```bash
pkill -INT -f 'throughput_logging|delay_logging'
pkill -f RAN_logging
```

`RAN_logging_v1.py` ignores Ctrl-C when started in the background, so it is stopped with `pkill -f RAN_logging`.

## Output files

| File | Contents |
|---|---|
| `iperf3_data_DD_MM_YY_HHMMSS_<TAG>.csv` | `unix_time, Date, Time, link, UL_Mbps, DL_Mbps` |
| `iperf3_log_..._<TAG>.txt` | Raw iperf3 output |
| `delay_data_..._<TAG>.csv` | `unix_time, Date, Time, link, seq, rtt_ms, lost` |
| `lte_log_..._<TAG>.txt` | Raw modem output (RAN + GPS); 4G and 5G only |

`<TAG>` is `5G`, `4G` or `SL`.

## Notes

- The server address `129.237.161.212` is the default in both throughput and delay scripts. Add `-s <IP>` only if the server changes.
- The iperf3 server accepts one client per port. Do not test the port (or run a separate iperf3) right before starting the throughput logger, or the server resets the connection. The loggers retry automatically if the connection drops.
- Throughput is not rate-capped. Expect high data use on cellular SIMs.
- 5G is non-standalone: NR attaches only while traffic is flowing, so RAN logged without throughput running will mostly show LTE only.
- RAN logs about 0.8–0.9 samples/s (5G) and 0.6–0.85 samples/s (4G), slightly fewer than throughput and delay; streams are aligned in post-processing.
- The modem's Wi-Fi should be off during runs.

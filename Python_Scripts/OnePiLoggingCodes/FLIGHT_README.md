# UAV AirScope – One-Pi logging: how to run a session

This Pi logs **5G, 4G and Starlink at the same time**. The network is already set up. Everything below is run in a terminal **on the Pi, with a monitor and keyboard attached**, and every step has been tested on this Pi. Follow the steps in order. If something fails, see **Troubleshooting** at the end.

**This README assumes the links (`5g-link`, `4g-link`, `sl-link`) are already set up on the Pi. If you are starting from scratch, follow `onePireadme.md` first.**

| | |
|---|---|
| Pi login | `kufcs` |
| Scripts and data | `~/Desktop/OnPiCodes` (each run is saved in `~/Desktop/OnPiCodes/logs/<date_time>/`) |
| Python environment | `~/venv-airscope` |
| Server | `129.237.161.212` |

| Link | Profile | Pi address | Modem | Adapter MAC | Server ports (iperf3 / delay) |
|---|---|---|---|---|---|
| 5G (AT&T) | `5g-link` | `192.168.168.250` | `192.168.168.20` | `00:e0:4c:13:72:88` | 5201 / 5202 |
| 4G (Verizon) | `4g-link` | `192.168.169.250` | `192.168.169.1` | `00:e0:4c:14:2b:88` | 6201 / 6202 |
| Starlink | `sl-link` | `192.168.1.250` | `192.168.1.1` | built-in port `eth0` | 7201 / 7202 |

---

## Step 0. Power up

1. **Hardware:** modems and Starlink powered; USB adapters in the Pi's **black USB 2 ports**; Starlink router cabled to the Pi's **built-in** Ethernet port; monitor and keyboard on the Pi.
2. **Power the Pi on** by plugging in the power (a cold start). Don't use `sudo reboot`: after a reboot, a USB adapter was sometimes missing.
3. Log in and open a terminal.

## Step 1. Check the links

```bash
ip -br link
nmcli -f NAME,DEVICE con show --active
ip route | grep default
```

**All three OK looks like:**

```
eth0   UP   2c:cf:67:...            <- Starlink (built-in)
ethX   UP   00:e0:4c:13:72:88       <- 5G adapter (eth1 or eth2)
ethX   UP   00:e0:4c:14:2b:88       <- 4G adapter (eth1 or eth2)

sl-link  eth0
5g-link  ethX
4g-link  ethX

default via 192.168.1.1 dev eth0 ...
default via 192.168.168.20 dev ethX ...
default via 192.168.169.1 dev ethX ...
```

Then check each link reaches the internet **through its own modem**:

```bash
for s in 192.168.168.250 192.168.169.250 192.168.1.250; do ip route get 129.237.161.212 from $s | head -1; done
for s in 192.168.168.250 192.168.169.250 192.168.1.250; do echo -n "$s: "; ping -c 2 -I $s 8.8.8.8 | tail -1; done
```

Each line must show its own modem (`.168.20`, `.169.1`, `.1.1`), and each ping an `rtt` line. **If a link is missing or fails, see Troubleshooting before going on.**

## Step 2. Public IPs (every session)

**Run this and send the three lines to the server admin to open the ports. The IPs change between sessions** (AT&T even without a restart, Starlink after a power cut, any modem after a restart).

```bash
for L in "5G:192.168.168.250:5201,5202" "4G:192.168.169.250:6201,6202" "Starlink:192.168.1.250:7201,7202"; do
  n=${L%%:*}; r=${L#*:}; s=${r%%:*}; p=${r#*:}
  echo "$n ($s): public IP $(curl -s --interface $s ifconfig.me)  $(curl -s --interface $s ipinfo.io/org)  -> ports $p"
done
```

Example:

```
5G (192.168.168.250): public IP 107.123.1.10  AS7018 AT&T Enterprises, LLC  -> ports 5201,5202
4G (192.168.169.250): public IP 174.213.208.152  AS6167 Verizon Business  -> ports 6201,6202
Starlink (192.168.1.250): public IP 153.66.61.235  AS14593 Space Exploration Technologies Corporation  -> ports 7201,7202
```

The three IPs must be different, and the carriers right (AT&T / Verizon / SpaceX). A line with no IP means that link didn't answer in time: run it again.

## Step 3. Short test (30 s, all three at once)

Once the ports are open:

```bash
iperf3 -c 129.237.161.212 -p 5201 -B 192.168.168.250 -t 30 --bidir > /tmp/t5g.txt 2>&1 &
iperf3 -c 129.237.161.212 -p 6201 -B 192.168.169.250 -t 30 --bidir > /tmp/t4g.txt 2>&1 &
iperf3 -c 129.237.161.212 -p 7201 -B 192.168.1.250   -t 30 --bidir > /tmp/tsl.txt 2>&1 &
wait; for f in t5g t4g tsl; do echo "== $f"; grep -E 'error|sender|receiver' /tmp/$f.txt; done
```

**Pass:** each link shows `TX-C` (upload) and `RX-C` (download) `sender`/`receiver` lines, and no `error`. **Then wait 30 s** before Step 4.

## Step 4. Full run

Everything in **one terminal**. Keep this terminal open for the whole run.

```bash
source ~/venv-airscope/bin/activate
cd ~/Desktop/OnPiCodes
RUN=logs/$(date +%Y%m%d_%H%M%S); mkdir -p $RUN/{5g,4g,sl}; echo $RUN

D=$RUN/5g; B=192.168.168.250
python3 throughput_logging_v1.py -p 5201 -tag 5g --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 5202 -tag 5g --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 5g -ip 192.168.168.20 -o $D > $D/ran_console.txt 2>&1 &

D=$RUN/4g; B=192.168.169.250
python3 throughput_logging_v1.py -p 6201 -tag 4g --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 6202 -tag 4g --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 4g -ip 192.168.169.1 -o $D > $D/ran_console.txt 2>&1 &

D=$RUN/sl; B=192.168.1.250
python3 throughput_logging_v1.py -p 7201 -tag starlink --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 7202 -tag starlink --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &

sleep 15
echo "loggers: $(pgrep -fc 'throughput_logging|delay_logging|RAN_logging')"
echo "RAN 5G: $(grep -ac servingcell $RUN/5g/lte_log_*_5G.txt)   RAN 4G: $(grep -ac servingcell $RUN/4g/lte_log_*_4G.txt)"
```

**Expected:** `loggers: 8`, and both RAN counts above 0. `$RUN` now holds this run's folder (e.g. `logs/20261209_142001`). **Keep this terminal open: Steps 5 and 6 use `$RUN` from it.**

## Step 5. Health check (any time during the run)

```bash
now=$(date +%s)
echo "== loggers running: $(pgrep -fc 'throughput_logging|delay_logging|RAN_logging') (need 8)"
pgrep -af 'throughput_logging|delay_logging|RAN_logging' | awk '{print "   ", $3, $4, $5, $6, $7}'
for d in 5g:5G 4g:4G sl:SL; do f=${d%%:*}; U=${d##*:}
  t=$(tail -1 $RUN/$f/iperf3_data_*_$U.csv | tr -d '\r'); y=$(tail -1 $RUN/$f/delay_data_*_$U.csv | tr -d '\r')
  echo "== $f  throughput: last row $(( now - ${t%%.*} ))s ago, UL,DL $(echo $t | cut -d, -f5,6)  |  delay: last row $(( now - ${y%%.*} ))s ago, RTT,lost $(echo $y | cut -d, -f6,7)"
done
echo "== RAN 5G: $(grep -ac servingcell $RUN/5g/lte_log_*_5G.txt)   RAN 4G: $(grep -ac servingcell $RUN/4g/lte_log_*_4G.txt)"
ip -br link | grep -q 2b:88 && echo "== 4G adapter present" || echo "== 4G ADAPTER GONE"
```

Run this in the Step 4 terminal. It uses `$RUN`, the run folder Step 4 created, so nothing needs to be typed.

**Healthy** (from a tested run):

```
== loggers running: 8 (need 8)
== 5g  throughput: last row 1s ago, UL,DL 0.000,1.020  |  delay: last row 0s ago, RTT,lost 209.587,0
== 4g  throughput: last row 2s ago, UL,DL 42.400,36.300  |  delay: last row 0s ago, RTT,lost 50.093,0
== sl  throughput: last row 1s ago, UL,DL 14.400,21.600  |  delay: last row 0s ago, RTT,lost 19.598,0
== RAN 5G: 480   RAN 4G: 276
== 4G adapter present
```

- "last row" a few seconds ago on every link (hundreds of seconds means that logger stopped)
- RAN counts growing between checks

A single `0.000` second on a weak link is normal. Many zero rows, or `lost` going up, means that link is struggling.

Disk space: `df -h /` (a run uses about 10 MB per hour).

> **Before takeoff: disconnect every other device from the Starlink Wi-Fi** (laptops, phones, tablets, anything). Not the Pi: it's on the Starlink cable and stays connected. Any other device on that Wi-Fi shares the same Starlink link and changes the Starlink measurements.

## Step 6. Stop, summarise, shut down

In the terminal from Step 4:

```bash
pkill -INT -f 'throughput_logging|delay_logging'; pkill -f RAN_logging; sleep 2
pgrep -af logging || echo "all stopped"
```

**Summary of the run:**

```bash
for L in 5g:5G 4g:4G sl:SL; do d=${L%%:*}; U=${L##*:}; D=$RUN/$d; echo "== $d"
  tr -d '\r' < $(ls $D/iperf3_data_*_$U.csv) | awk -F, 'NR>1{n++;u+=$5;x+=$6; if($5+0==0&&$6+0==0)z++} END{if(n)printf "throughput %d rows  UL %.1f  DL %.1f Mbps  zero-rows %d\n",n,u/n,x/n,z; else print "throughput: no data"}'
  tr -d '\r' < $(ls $D/delay_data_*_$U.csv) | awk -F, 'NR>1{n++; if($7+0==1)l++; else{s+=$6;k++}} END{if(n)printf "delay %d rows  RTT %.1f ms  lost %d\n",n,(k?s/k:0),l; else print "delay: no data"}'
  ls $D/lte_log_*_$U.txt >/dev/null 2>&1 && echo "RAN servingcell: $(cat $D/lte_log_*_$U.txt | grep -ac servingcell)"
done
du -sh $RUN
```

Expect about one throughput row and one delay row per second per link (a 40-minute run gave about 2,430 each).

**Shut down,** then remove the power once the Pi is off:

```bash
sudo shutdown -h now
```

**Wait about 30 s before starting another run**, so the 4G modem releases its session.

## Step 7. Package the run and send it

Do this whenever the Pi is next on (after landing, or back at the lab), in any terminal. It picks the **newest run folder by itself**, so nothing is typed, even if the Pi was switched off after the run. The archive goes **inside the `logs` folder**, next to the run:

```bash
cd ~/Desktop/OnPiCodes/logs
R=$(ls -d 2*/ | tail -1); R=${R%/}; echo "newest run: $R"
tar czf $R.tar.gz $R && ls -lh $R.tar.gz
```

Check that `newest run:` is the run you want (its name is the date and start time). If more than one run was made since the last package, list them with `ls -d 2*/` and package each one the same way.

Copy the `.tar.gz` from `~/Desktop/OnPiCodes/logs/` to a USB stick and send it.

---

## Troubleshooting

Every fix here was used on this Pi or the first one.

**A link or adapter is missing (Step 1)**

| What you see | Fix |
|---|---|
| Adapter (`00:e0:4c:...`) missing from `ip -br link`; `dmesg \| tail` shows `error -71` / `unable to enumerate USB device` | Unplug and replug that adapter in its black USB 2 port, wait 15 s, check again. Still missing: `sudo shutdown -h now`, remove power for 10 s, power on. The 4G adapter (`...2b:88`) has done this several times, once even mid-session; if it keeps happening, replace it |
| Adapter present, but its profile is not in the active list | `sudo nmcli con up 5g-link` (or `4g-link`, `sl-link`) |
| Port shows `NO-CARRIER` | Bad Ethernet cable (it happened with Starlink): try another cable, and check the modem/router is powered |
| `dmesg` shows the adapter repeatedly `reset SuperSpeed USB device` | It's in a blue USB 3 port: move it to a black USB 2 port |

**iperf error `Cannot assign requested address` (Step 3):** that link's Pi address is gone, because its adapter or profile is down. Go back to Step 1.

**Fewer than 8 loggers (Step 4)**

- Usually the **4G RAN logger** exited at start. See why with `tail -5 $RUN/4g/ran_console.txt`. Restart it after 30 s:

```bash
sleep 30; D=$RUN/4g; python3 RAN_logging_v1.py -tag 4g -ip 192.168.169.1 -o $D > $D/ran_console.txt 2>&1 &
```

- If it keeps showing `telnet: can't connect to remote host (127.0.0.1): Connection refused`, the 4G modem is holding an old session. **Restart the 4G modem** (power off for 10 s), wait 2–3 min, check `timeout 3 bash -c '</dev/tcp/192.168.169.1/23' && echo OPEN`, redo Step 2 (its public IP changes), and start a new run.

**During the run**

- **The 4G adapter disappears** (health check says `4G ADAPTER GONE`): replug it, and `4g-link` comes back by itself. Note the time.
- **Starlink power or battery swap:** its public IP changes. Redo Step 2 and send the new IP. The outage shows in the data as zero rows and lost probes. Note the time.

**No internet on the Pi at all:** run `ip rule`. Only `0`, `1101`, `1102`, `1103`, `32766` and `32767` should be listed. If there are `unreachable` lines:

```bash
sudo nmcli con mod 5g-link ipv4.routing-rules "priority 1101 from 192.168.168.250 table 101"
sudo nmcli con mod 4g-link ipv4.routing-rules "priority 1102 from 192.168.169.250 table 102"
sudo nmcli con mod sl-link ipv4.routing-rules "priority 1103 from 192.168.1.250 table 103"
sudo nmcli con up 5g-link; sudo nmcli con up 4g-link; sudo nmcli con up sl-link
```

**Don't:** turn on the `KU Anywhere` VPN during a session, connect the Pi itself to the Starlink Wi-Fi, or bring up `gopro-eth1` while the adapters are connected (it is tied to the name `eth1` and can take over an adapter).

---

## Switching a link off or on

All three profiles start by themselves. To switch one off for a session, or back on:

```bash
sudo nmcli con down 4g-link        # off  (or 5g-link, sl-link)
sudo nmcli con up 4g-link          # on again
```

A link switched off comes back by itself at the next power-up.

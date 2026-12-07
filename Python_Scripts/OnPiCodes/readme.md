# UAV AirScope – Logging Codes and Commands (one Pi, all three links at once)

Logs throughput, delay and RAN/GPS for the 4G, 5G and Starlink links **at the same time from one Raspberry Pi**. Each modem has its own Ethernet port on the Pi, and the Pi has a fixed address on each one. Policy routing sends each logger out through its own modem, chosen by the address the logger sends from (`--bind`).

## Wiring and addresses

| Link | Pi port | Pi address (static) | Modem / gateway | Routing table | iperf3 / delay ports |
|---|---|---|---|---|---|
| Starlink | built-in Ethernet (`eth0`) | `192.168.1.250` | `192.168.1.1` | 103 `modemstarlink` | 7201 / 7202 |
| 5G | USB adapter A | `192.168.168.250` | `192.168.168.20` | 101 `modem5g` | 5201 / 5202 |
| 4G | USB adapter B | `192.168.169.250` | `192.168.169.1` | 102 `modem4g` | 6201 / 6202 |

- Starlink is on the built-in port because it carries the most traffic.
- The USB adapters are tied to their modem by **MAC address**, not by `eth1`/`eth2`, because those names can swap between boots. Label each adapter and always plug it into the same modem.
- `.250` must be outside each modem's DHCP range. Check the range in each modem's web interface (and the Starlink router's) and pick another address if `.250` is inside it.
- On a Pi 4 or 5, use the blue USB 3 ports. Gigabit adapters with a Realtek RTL8153 or ASIX AX88179 chip work without extra drivers.

## Files

| File | What it logs | Links |
|---|---|---|
| `throughput_logging_v1.py` | UL/DL throughput (iperf3, bidirectional), 1 row per second | 4G, 5G, Starlink |
| `delay_logging_v1.py` | Round-trip delay, 1 probe per second | 4G, 5G, Starlink |
| `RAN_logging_v1.py` | Modem RAN metrics + GPS (via modem telnet) | 4G, 5G |

The throughput and delay loggers have one new option, `--bind <Pi address>`. Without it they behave exactly as before.

## Requirements

- Python 3, plus `pip install telnetlib3 nest_asyncio` for the RAN logger
- `iperf3` installed on the Pi
- Raspberry Pi OS Bookworm (uses NetworkManager; check with `nmcli -v`)
- Two USB-to-Ethernet adapters
- An iperf3 server running on `129.237.161.212` for each throughput port: `iperf3 -s -p 5201 -D`, `iperf3 -s -p 6201 -D`, `iperf3 -s -p 7201 -D`. Delay ports 5202, 6202, 7202 only need to be open in the firewall.
- The Pi's clock synced before logging (`timedatectl` → `System clock synchronized: yes`)
- Wi-Fi off on all three modems

## One-time setup

Do this once on the Pi. The settings survive reboots, and NetworkManager re-applies each link's routes and rules whenever that link reconnects (e.g. after a loose cable).

- Steps 1–5: a static IP on each Ethernet port, with its own routing table and rule.
- Steps 6–7: names for the tables, and a guard rule so one link's traffic can never fall through to another modem.
- Steps 8–9: reverse-path filter, reboot, check.

Do the setup over Wi-Fi SSH or with a monitor and keyboard: the Ethernet configuration changes during it.

### 1. Plug in the adapters and find their MAC addresses

Plug in **only USB adapter A** (the one for 5G) and run:

```bash
ip -br link
```

A new line appears, e.g. `eth1  DOWN  00:e0:4c:68:12:34 ...`. The `xx:xx:xx:xx:xx:xx` value is its MAC. Write it on the adapter's label. Then plug in **adapter B** (for 4G), run the command again, and note the MAC of the second new line.

The built-in port is always `eth0`, so it needs no MAC.

Put the two MACs into variables (used in steps 3 and 4):

```bash
MAC5G=AA:AA:AA:AA:AA:AA    # adapter A -> 5G modem
MAC4G=BB:BB:BB:BB:BB:BB    # adapter B -> 4G modem
```

Each line of the commands in steps 2–4 does one thing:

| Setting | What it does |
|---|---|
| `con-name 5g-link` | Name of this profile in NetworkManager |
| `ifname eth0` / `ifname "*" ethernet.mac-address $MAC5G` | Which port: by name for the built-in port, by MAC for USB adapters (their `eth1`/`eth2` names can swap) |
| `ipv4.method manual` | Static IP, no DHCP |
| `ipv4.addresses 192.168.168.250/24` | The Pi's static IP on this port |
| `ipv4.gateway 192.168.168.20` | The modem |
| `ipv4.dns 8.8.8.8` | DNS server (needed with a static IP) |
| `ipv4.route-metric 200` | Which link the Pi uses for its own traffic: lowest wins (Starlink) |
| `ipv4.routes "... table=101"` | This modem's own routing table |
| `ipv4.routing-rules "... from 192.168.168.250 table 101"` | Traffic sent from this IP uses this modem's table |
| `ipv6.method disabled` | No IPv6, so nothing leaks around the rules |

### 2. Static IP for Starlink (built-in port)

```bash
sudo nmcli con add type ethernet con-name sl-link ifname eth0 \
  ipv4.method manual ipv4.addresses 192.168.1.250/24 ipv4.gateway 192.168.1.1 \
  ipv4.dns 8.8.8.8 ipv4.route-metric 100 \
  ipv4.routes "192.168.1.0/24 table=103, 0.0.0.0/0 192.168.1.1 table=103" \
  ipv4.routing-rules "priority 1103 from 192.168.1.250 table 103" \
  ipv6.method disabled
```

### 3. Static IP for 5G (USB adapter A)

```bash
sudo nmcli con add type ethernet con-name 5g-link ifname "*" ethernet.mac-address $MAC5G \
  ipv4.method manual ipv4.addresses 192.168.168.250/24 ipv4.gateway 192.168.168.20 \
  ipv4.dns 8.8.8.8 ipv4.route-metric 200 \
  ipv4.routes "192.168.168.0/24 table=101, 0.0.0.0/0 192.168.168.20 table=101" \
  ipv4.routing-rules "priority 1101 from 192.168.168.250 table 101" \
  ipv6.method disabled
```

### 4. Static IP for 4G (USB adapter B)

```bash
sudo nmcli con add type ethernet con-name 4g-link ifname "*" ethernet.mac-address $MAC4G \
  ipv4.method manual ipv4.addresses 192.168.169.250/24 ipv4.gateway 192.168.169.1 \
  ipv4.dns 8.8.8.8 ipv4.route-metric 300 \
  ipv4.routes "192.168.169.0/24 table=102, 0.0.0.0/0 192.168.169.1 table=102" \
  ipv4.routing-rules "priority 1102 from 192.168.169.250 table 102" \
  ipv6.method disabled
```

Each command should print `Connection '...' successfully added.`

### 5. Remove the old DHCP profile on eth0

The Pi comes with a DHCP profile on the built-in port. If it stays, it competes with `sl-link`.

```bash
nmcli con show                              # lists all profiles
sudo nmcli con delete "Wired connection 1"  # only if it is listed
```

### 6. Name the routing tables

Only changes how `ip rule` and `ip route` print the tables (`modem5g` instead of `101`). NetworkManager keeps using the numbers.

```bash
sudo mkdir -p /etc/iproute2/rt_tables.d
printf '101 modem5g\n102 modem4g\n103 modemstarlink\n' | sudo tee /etc/iproute2/rt_tables.d/modems.conf
```

### 7. Guard rule per modem

If a link's table is ever empty (link down), traffic from that link's address fails as "unreachable" instead of going out through another modem and being logged under the wrong link.

```bash
sudo nmcli con mod 5g-link +ipv4.routing-rules "priority 1201 from 192.168.168.250 type unreachable"
sudo nmcli con mod 4g-link +ipv4.routing-rules "priority 1202 from 192.168.169.250 type unreachable"
sudo nmcli con mod sl-link +ipv4.routing-rules "priority 1203 from 192.168.1.250 type unreachable"
```

If `nmcli` rejects `type unreachable`, skip this step; the rest still works.

### 8. Loose reverse-path filter, then reboot

Replies for one modem can arrive on an interface the Pi would not choose for that server by default, and the strict filter drops them.

```bash
echo -e "net.ipv4.conf.all.rp_filter=2\nnet.ipv4.conf.default.rp_filter=2" | sudo tee /etc/sysctl.d/90-multilink.conf
sudo reboot
```

### 9. Check after reboot

With all three modems connected and powered:

```bash
nmcli con show --active        # sl-link, 5g-link, 4g-link all listed
ip -4 -br addr                 # the three .250 addresses
ip rule                        # 1101-1103 lookup modem5g/modem4g/modemstarlink, 1201-1203 unreachable
```

```
eth0   UP   192.168.1.250/24      <- Starlink
eth1   UP   192.168.168.250/24    <- 5G   (eth1/eth2 may be swapped; that is fine)
eth2   UP   192.168.169.250/24    <- 4G
```

If an address is missing, that adapter's cable or modem is not connected, or its MAC in step 3 or 4 is wrong (check with `nmcli con show 5g-link | grep mac-address`).

### Changing or removing a static IP later

**Skip this during the first setup.** Use it only if something has to change later.

#### Change an address

**When:** the `.250` address turns out to be in use, or inside a modem's DHCP range.

Example for 5G, moving the Pi from `.250` to `.240`:

```bash
sudo nmcli con mod 5g-link ipv4.addresses 192.168.168.240/24 \
  ipv4.routing-rules "priority 1101 from 192.168.168.240 table 101, priority 1201 from 192.168.168.240 type unreachable"
```

Then apply the change:

```bash
sudo nmcli con up 5g-link
```

- Give both rules in `ipv4.routing-rules`: this setting replaces all of the profile's rules.
- Use the new address in `--bind` in the 5G start commands.
- For 4G use `4g-link`, table `102` and priorities `1102` / `1202`; for Starlink use `sl-link`, table `103` and priorities `1103` / `1203`.

#### Delete a link's profile

**When:** you no longer use that modem with this Pi, or you want to redo its setup from scratch (then rerun its command from steps 2–4 and step 7).

```bash
sudo nmcli con delete 5g-link
```

This removes the static IP, the routing table and the rules for that link. The other links are not affected.

## Which IP you see where

| Where you look | What you see |
|---|---|
| Pi, `ip -4 -br addr` | The three static IPs: `192.168.1.250`, `192.168.168.250`, `192.168.169.250` |
| Modem web page, LAN | The modem itself: `192.168.168.20` (5G), `192.168.169.1` (4G), `192.168.1.1` (Starlink). The Pi is **not** in the DHCP leases (it did not ask for an address); it may show as `.250` under connected devices / ARP |
| Modem web page, WAN | The address the carrier gave the modem; unrelated to the Pi |
| Server / internet | One public IP per modem |

Check each link's public IP from the Pi. All three must be different:

**Before each run, run this and send the three IPs to the server admin, so the ports are opened for them: 5G → 5201, 5202 · 4G → 6201, 6202 · Starlink → 7201, 7202. The IPs can change between runs.**

```bash
curl -s --interface 192.168.168.250 ifconfig.me; echo    # 5G
curl -s --interface 192.168.169.250 ifconfig.me; echo    # 4G
curl -s --interface 192.168.1.250   ifconfig.me; echo    # Starlink
```

If two are the same, those two links go out the same modem. A plain `curl ifconfig.me` shows only the Starlink IP (the Pi's default). If the server firewall allows only known addresses, these three must be allowed; cellular public IPs can change when a modem reconnects.

## Checks before each run

**1. Public IPs: run this before every run and send the three IPs to the server admin to open the ports (5G → 5201, 5202 · 4G → 6201, 6202 · Starlink → 7201, 7202).**

```bash
curl -s --interface 192.168.168.250 ifconfig.me; echo    # 5G
curl -s --interface 192.168.169.250 ifconfig.me; echo    # 4G
curl -s --interface 192.168.1.250   ifconfig.me; echo    # Starlink
```

**2. Addresses and routing:**

```bash
ip -4 -br addr                                      # three addresses: .1.250, .168.250, .169.250
ip rule | grep modem                                # three rules: modem5g, modem4g, modemstarlink
for s in 192.168.168.250 192.168.169.250 192.168.1.250; do ip route get 129.237.161.212 from $s | head -1; done
```

Each `route get` line must show **its own** modem after `via`:

```
129.237.161.212 from 192.168.168.250 via 192.168.168.20 dev ethX table modem5g
129.237.161.212 from 192.168.169.250 via 192.168.169.1 dev ethX table modem4g
129.237.161.212 from 192.168.1.250 via 192.168.1.1 dev eth0 table modemstarlink
```

If a line shows another modem's gateway or `unreachable`, that link's cable or adapter is not up. Then check the modems' telnet:

```bash
timeout 3 bash -c '</dev/tcp/192.168.168.20/23' && echo 5G-TELNET-OPEN || echo 5G-REFUSED
timeout 3 bash -c '</dev/tcp/192.168.169.1/23' && echo 4G-TELNET-OPEN || echo 4G-REFUSED
```

Optional quick test of all three links at once (30 s, before starting the loggers; leave a few seconds after it ends so the servers are free):

```bash
iperf3 -c 129.237.161.212 -p 5201 -B 192.168.168.250 -t 30 -J > modem5g.json &
iperf3 -c 129.237.161.212 -p 6201 -B 192.168.169.250 -t 30 -J > modem4g.json &
iperf3 -c 129.237.161.212 -p 7201 -B 192.168.1.250 -t 30 -J > modemstarlink.json &
wait; grep -h '"error"' modem*.json || echo "no errors"
```

## Commands

Run from the folder that holds the three scripts. All eight loggers run at the same time. Run all the blocks below **in the same terminal**, one after the other.

### Run folder (first, once per run)

Creates one folder named after the start time, with `5g`, `4g` and `sl` inside it:

```bash
RUN=logs/$(date +%Y%m%d_%H%M%S); mkdir -p $RUN/{5g,4g,sl}; echo $RUN
```

Example: `logs/20261207_140512/5g`, `.../4g`, `.../sl`. A new run gets a new folder, so nothing is overwritten.

### 5G (modem 192.168.168.20, ports 5201 / 5202)

```bash
D=$RUN/5g; B=192.168.168.250
python3 throughput_logging_v1.py -p 5201 -tag 5g --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 5202 -tag 5g --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 5g -ip 192.168.168.20 -o $D > /dev/null 2>&1 &
```

### 4G (modem 192.168.169.1, ports 6201 / 6202)

```bash
D=$RUN/4g; B=192.168.169.250
python3 throughput_logging_v1.py -p 6201 -tag 4g --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 6202 -tag 4g --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 4g -ip 192.168.169.1 -o $D > /dev/null 2>&1 &
```

### Starlink (router 192.168.1.1, ports 7201 / 7202, no RAN logging)

```bash
D=$RUN/sl; B=192.168.1.250
python3 throughput_logging_v1.py -p 7201 -tag starlink --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 7202 -tag starlink --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
```

The RAN logger needs no `--bind`: it talks to the modem directly on that modem's own subnet.

### Check and stop

```bash
pgrep -af logging                                  # what is running: 8 loggers
pkill -INT -f 'throughput_logging|delay_logging'   # stop throughput + delay (all links)
pkill -f RAN_logging                               # stop RAN (ignores Ctrl-C in background)
ls -R $RUN                                         # files of this run
```

`$RUN` only exists in the terminal where it was set. In a new terminal, the latest run is `ls -td logs/*/ | head -1`.

## Output files

| File | Contents |
|---|---|
| `iperf3_data_DD_MM_YY_HHMMSS_<TAG>.csv` | `unix_time, Date, Time, link, UL_Mbps, DL_Mbps` |
| `iperf3_log_..._<TAG>.txt` | Raw iperf3 output |
| `delay_data_..._<TAG>.csv` | `unix_time, Date, Time, link, seq, rtt_ms, lost` |
| `lte_log_..._<TAG>.txt` | Raw modem output (RAN + GPS); 4G and 5G only |

`<TAG>` is `5G`, `4G` or `SL`. Same files and columns as single-link runs, so processing is unchanged.

## Notes

- `129.237.161.212` is the default server in the throughput and delay scripts. Add `-s <IP>` only if the server changes.
- The iperf3 server accepts one client per port. Do not test the port or run a separate iperf3 right before starting the throughput logger, or the server resets the connection. The loggers retry automatically.
- Throughput is not rate-capped; with 4G and 5G running together, both SIMs use data at the same time.
- 5G is non-standalone: NR attaches only while traffic is flowing.
- RAN logs about 0.8–0.9 samples/s (5G) and 0.6–0.85 samples/s (4G) when one link runs at a time. With all three running, the Pi is busier; check the rates after the first run.
- The delay logger now logs a probe as lost (`lost=1`, empty RTT) when the link is down or the bind address is gone. Before, an instant "network unreachable" error was logged as a tiny RTT.
- If a cable is pulled mid-run, that link's loggers keep retrying and recover when it is plugged back in; the other links are not affected.
- Keep the modems' Wi-Fi off during runs.

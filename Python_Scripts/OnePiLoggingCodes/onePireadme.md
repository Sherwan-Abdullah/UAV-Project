# UAV AirScope – One Raspberry Pi, 4G + 5G + Starlink at the same time

**Follow this only for the first time setting up a new PI, For running the codes and once the setup is done look into ''FLIGHT_README.md''**

Logs throughput, delay and RAN/GPS for the 4G, 5G and Starlink links **at the same time from one Raspberry Pi**. Each modem is on its own Ethernet port of the Pi, the Pi has a fixed (static) address on each port, and policy routing sends each logger out through its own modem, chosen by the address the logger sends from (`--bind`).

Follow the sections in order. **On a Pi that was used before, start with STEP 0** to remove old settings. Sections 1–6 are done once; sections 7–9 are done for every run.

## Contents

0. **STEP 0: check and remove old settings (start from scratch)**
1. Hardware and addresses
2. Install software and copy the files
3. Identify which adapter is on which modem
4. Static IPs and routing (one-time)
5. Check after reboot
6. Server setup
7. Before each run: public IPs and checks
8. Run the loggers
9. Stop and summarise
10. Troubleshooting
11. Output files and notes

---

## STEP 0: Check and remove old settings (start from scratch)

**Do this first on any Pi where this setup was tried before**, so nothing left over interferes: network profiles, routing rules and the three config files from an earlier attempt. Do it with **Wi-Fi SSH or a monitor and keyboard**: removing the Ethernet profiles drops any SSH connection over Ethernet. Wi-Fi profiles are kept.

### **0.1 Check what is there (changes nothing)**

```bash
echo "== profiles";            nmcli -f NAME,TYPE,DEVICE con show
echo "== addresses";           ip -4 -br addr
echo "== routing rules";       ip rule
echo "== default routes";      ip route | grep default
echo "== tables 101-103";      for t in 101 102 103; do ip route show table $t; done
echo "== config files";        ls /etc/NetworkManager/conf.d/ /etc/iproute2/rt_tables.d/ /etc/sysctl.d/ 2>/dev/null
```

**Leftovers to look for:**

| Check | Clean Pi | Leftover (to remove in 0.2) |
|---|---|---|
| profiles | Wi-Fi profiles, `lo`, maybe `Wired connection 1` | `sl-link`, `5g-link`, `4g-link`, `dhcp0`, `dhcp1`, any other `ethernet` profile |
| routing rules | only `0`, `32766`, `32767` | anything between them (e.g. `1101 ... lookup 101`, `unreachable`, `from 192.168.x.x lookup ...`) |
| tables 101-103 | empty | any routes |
| config files | no `no-auto-default.conf`, `modems.conf`, `90-multilink.conf` | any of these three |

### **0.2 Remove everything**

**Delete every Ethernet profile** (Wi-Fi and `lo` are kept):

```bash
nmcli -t -f NAME,TYPE con show | awk -F: '$2=="802-3-ethernet"{print $1}' | while read -r n; do echo "deleting: $n"; sudo nmcli con delete "$n"; done
```

**Remove old config files:**

```bash
sudo rm -f /etc/NetworkManager/conf.d/no-auto-default.conf
sudo rm -f /etc/iproute2/rt_tables.d/modems.conf
sudo rm -f /etc/sysctl.d/90-multilink.conf
```

`no-auto-default.conf` must go: section 3 needs the Pi's automatic DHCP to identify the adapters.

**Remove leftover routing rules and tables** (e.g. from manual `ip rule` / `ip route` commands):

```bash
for p in $(ip rule | awk -F: '$1+0>0 && $1+0<32766 {print $1}'); do sudo ip rule del priority $p; done
for t in 101 102 103; do sudo ip route flush table $t 2>/dev/null; done
```

**Restart with a full power cycle:** `sudo shutdown -h now`, wait until the Pi is off, **remove the power for 10 s**, then power it on. (A cold start also avoids the USB adapter problem in section 10.)

### **0.3 Check the Pi is clean**

```bash
nmcli -f NAME,TYPE,DEVICE con show
ip rule
ls /etc/NetworkManager/conf.d/ /etc/iproute2/rt_tables.d/ /etc/sysctl.d/ 2>/dev/null
```

**Clean means:**

- Profiles: only Wi-Fi profiles, `lo`, and automatic `Wired connection ...` profiles (NetworkManager creates these again on its own; that is expected and needed for section 3).
- `ip rule`: only `0`, `32766`, `32767`.
- None of `no-auto-default.conf`, `modems.conf`, `90-multilink.conf`.

### **Then continue from section 1 below, in order.**

---

## 1. Hardware and addresses

| Link | Pi port | Pi address (static) | Modem / gateway | Routing table | iperf3 / delay ports |
|---|---|---|---|---|---|
| Starlink | built-in Ethernet (`eth0`) | `192.168.1.250` | `192.168.1.1` | 103 `modemstarlink` | 7201 / 7202 |
| 5G | USB Ethernet adapter | `192.168.168.250` | `192.168.168.20` | 101 `modem5g` | 5201 / 5202 |
| 4G | USB Ethernet adapter | `192.168.169.250` | `192.168.169.1` | 102 `modem4g` | 6201 / 6202 |

- **Modem addresses:** check them on each modem's web page. On our setup the 5G modem is `192.168.168.20`, the 4G modem `192.168.169.1`, the Starlink router `192.168.1.1`. If yours differ, change them everywhere in this file.
- **Starlink** always goes on the Pi's **built-in** Ethernet port.
- **USB adapters:** gigabit USB-to-Ethernet adapters (Realtek RTL8153 or ASIX AX88179 chip; no extra drivers needed). Plug them into the **black USB 2 ports**: on our Pi 5 an RTL8153 in a blue USB 3 port kept resetting. USB 2 (~300 Mbps) is more than the cellular links carry.
- **Label each adapter** (5G / 4G) and keep it on the same modem and in the same USB port. The profiles are tied to each adapter's MAC address.
- **Power supply:** official Raspberry Pi 27 W (5 V, 5 A) USB-C supply.
- **Modems:** Wi-Fi off (web interface). The Starlink router's Wi-Fi usually cannot be turned off: keep phones and laptops off it during runs.
- **Pi Wi-Fi:** keep it working (or a monitor and keyboard attached). The Ethernet setup changes during section 4, and SSH over Ethernet will drop.

## 2. Install software and copy the files

Needs Raspberry Pi OS **Bookworm or newer** (uses NetworkManager). Check:

```bash
nmcli -v                                       # must print a version
grep VERSION_CODENAME /etc/os-release          # bookworm or newer
```

If `nmcli` is not found, the OS is too old: reflash with current Raspberry Pi OS.

Install the tools and the Python environment:

```bash
sudo apt update
sudo apt install -y iperf3 iputils-arping traceroute curl
python3 -m venv ~/venv-airscope   # or any env that you may activate
source ~/venv-airscope/bin/activate
pip install telnetlib3 nest_asyncio
```

Copy the three scripts into one folder:

```bash
mkdir -p ~/AirScopeData/OnePiLoggingCodes   # Any folder on the Pi
# copy throughput_logging_v1.py, delay_logging_v1.py, RAN_logging_v1.py into it
ls ~/AirScopeData/OnePiLoggingCodes
```

Clock: the Pi has no battery clock. Before any logging, `timedatectl status | grep synchronized` must say `yes`.

## 3. Identify which adapter is on which modem

Do not assume `eth1` is 5G: on our Pi the 5G adapter came up as `eth2`. Let each modem tell you.

Plug the USB adapters in **one at a time**, each already cabled to its modem. The commands below print only the interface that appeared since the last step, so each new line can only be that adapter.

**Step 1.** Cable the Starlink router to the Pi's built-in port. Cable one USB adapter to the **5G** modem and the other to the **4G** modem, but leave both adapters **unplugged from the Pi**. Then record what the Pi has now:

```bash
ip -br link | awk '{print $1, $3}' > /tmp/before.txt; cat /tmp/before.txt
```

**Step 2.** Plug the **5G** adapter into a black USB 2 port, then:

```bash
sleep 10; ip -br link | awk '{print $1, $3}' | grep -vxFf /tmp/before.txt
ip -br link | awk '{print $1, $3}' > /tmp/before.txt
```

It prints one line, e.g. `eth2 00:e0:4c:13:72:88`. That is the **5G** adapter: note the MAC.

**Step 3.** Plug the **4G** adapter into the other black USB 2 port, then:

```bash
sleep 10; ip -br link | awk '{print $1, $3}' | grep -vxFf /tmp/before.txt
```

It prints one line, e.g. `eth1 00:e0:4c:14:2b:88`. That is the **4G** adapter: note the MAC.

If a step prints nothing, the adapter was not detected: replug it and run that step again, or see section 10.

**Step 4.** Confirm with the addresses the modems handed out (the Pi is still on its default automatic DHCP):

```bash
ip -4 -br addr
ip -br link
```

Example:

```
eth0  UP  192.168.1.217/24        <- Starlink
eth1  UP  192.168.169.105/24      <- 4G   (192.168.169.x)
eth2  UP  192.168.168.169/24      <- 5G   (192.168.168.x)

eth1  UP  00:e0:4c:14:2b:88 ...
eth2  UP  00:e0:4c:13:72:88 ...
```

- The adapter with a `192.168.168.x` address must be the one you noted as **5G**; the one with `192.168.169.x` must be **4G**. If they don't match, the cables are on the other modems: trust the addresses.
- Write each MAC on the adapter's label.
- If an adapter is missing from `ip -br link`, see section 10.

Check the static `.250` addresses are free on each network:

```bash
sudo arping -D -c 3 -I eth0 192.168.1.250   && echo FREE || echo IN-USE    # Starlink port
sudo arping -D -c 3 -I eth2 192.168.168.250 && echo FREE || echo IN-USE    # 5G port (use your eth name)
sudo arping -D -c 3 -I eth1 192.168.169.250 && echo FREE || echo IN-USE    # 4G port (use your eth name)
```

All three must say `FREE`. If one says `IN-USE`, pick another address in that subnet and use it everywhere in this file.

## 4. Static IPs and routing (one-time)

Settings survive reboots and are re-applied by NetworkManager whenever a link reconnects.

> [!IMPORTANT]
> **4.1 Put your two MACs in variables: the MACs you noted in section 3, one adapter at a time.**

```bash
MAC5G=00:e0:4c:13:72:88    # replace with YOUR 5G adapter's MAC
MAC4G=00:e0:4c:14:2b:88    # replace with YOUR 4G adapter's MAC
```

What each setting in the next commands does:

| Setting | What it does |
|---|---|
| `con-name 5g-link` | Name of the profile in NetworkManager |
| `ifname eth0` / `ifname "*" ethernet.mac-address $MAC5G` | Which port: by name for the built-in port, by MAC for USB adapters (their `eth` names can swap) |
| `ipv4.method manual` | Static IP, no DHCP |
| `ipv4.addresses 192.168.168.250/24` | The Pi's static IP on that port |
| `ipv4.gateway 192.168.168.20` | The modem |
| `ipv4.dns 8.8.8.8` | DNS server (needed with a static IP) |
| `ipv4.route-metric` | Which link the Pi uses for its own traffic: lowest wins (Starlink 100, 5G 200, 4G 300) |
| `ipv4.routes "... table=101"` | This modem's own routing table |
| `ipv4.routing-rules "... from 192.168.168.250 table 101"` | Traffic sent from this address uses this modem's table |
| `ipv6.method disabled` | No IPv6 |

**4.2 Starlink (built-in port):**

```bash
sudo nmcli con add type ethernet con-name sl-link ifname eth0 \
  ipv4.method manual ipv4.addresses 192.168.1.250/24 ipv4.gateway 192.168.1.1 \
  ipv4.dns 8.8.8.8 ipv4.route-metric 100 \
  ipv4.routes "192.168.1.0/24 table=103, 0.0.0.0/0 192.168.1.1 table=103" \
  ipv4.routing-rules "priority 1103 from 192.168.1.250 table 103" \
  ipv6.method disabled
```

**4.3 5G (USB adapter):**

```bash
sudo nmcli con add type ethernet con-name 5g-link ifname "*" ethernet.mac-address $MAC5G \
  ipv4.method manual ipv4.addresses 192.168.168.250/24 ipv4.gateway 192.168.168.20 \
  ipv4.dns 8.8.8.8 ipv4.route-metric 200 \
  ipv4.routes "192.168.168.0/24 table=101, 0.0.0.0/0 192.168.168.20 table=101" \
  ipv4.routing-rules "priority 1101 from 192.168.168.250 table 101" \
  ipv6.method disabled
```

**4.4 4G (USB adapter):**

```bash
sudo nmcli con add type ethernet con-name 4g-link ifname "*" ethernet.mac-address $MAC4G \
  ipv4.method manual ipv4.addresses 192.168.169.250/24 ipv4.gateway 192.168.169.1 \
  ipv4.dns 8.8.8.8 ipv4.route-metric 300 \
  ipv4.routes "192.168.169.0/24 table=102, 0.0.0.0/0 192.168.169.1 table=102" \
  ipv4.routing-rules "priority 1102 from 192.168.169.250 table 102" \
  ipv6.method disabled
```

Each command prints `Connection '...' successfully added.`

**4.5 Remove the automatic DHCP profiles and stop new ones being created:**

```bash
nmcli con show
```

Delete every `Wired connection ...` in the list, one per command (leave Wi-Fi profiles and `lo` alone):

```bash
sudo nmcli con delete "Wired connection 1"
sudo nmcli con delete "Wired connection 2"
sudo nmcli con delete "Wired connection 3"
```

Then:

```bash
echo -e "[main]\nno-auto-default=*" | sudo tee /etc/NetworkManager/conf.d/no-auto-default.conf
```

**4.6 Name the routing tables** (only changes how `ip rule` / `ip route` print them):

```bash
sudo mkdir -p /etc/iproute2/rt_tables.d
printf '101 modem5g\n102 modem4g\n103 modemstarlink\n' | sudo tee /etc/iproute2/rt_tables.d/modems.conf
```

**4.7 Loose reverse-path filter, then reboot:**

```bash
echo -e "net.ipv4.conf.all.rp_filter=2\nnet.ipv4.conf.default.rp_filter=2" | sudo tee /etc/sysctl.d/90-multilink.conf
sudo reboot
```

**Do not add `type unreachable` "guard" rules with nmcli.** We tried: NetworkManager stored them without their `from` address, and they blocked all traffic on the Pi (Ethernet and Wi-Fi).

## 5. Check after reboot

```bash
nmcli con show --active
ip -4 -br addr
ip rule
ip route | grep default
for s in 192.168.168.250 192.168.169.250 192.168.1.250; do ip route get 129.237.161.212 from $s | head -1; done
ping -c 3 -I 192.168.168.250 8.8.8.8
ping -c 3 -I 192.168.169.250 8.8.8.8
ping -c 3 -I 192.168.1.250 8.8.8.8
```

Expected:

- Active: `sl-link`, `5g-link`, `4g-link`
- Addresses: `192.168.1.250`, `192.168.168.250`, `192.168.169.250`
- `ip rule`: `1101 ... lookup modem5g`, `1102 ... lookup modem4g`, `1103 ... lookup modemstarlink`, and **no** `unreachable` lines
- Three default routes: via `192.168.1.1`, `192.168.168.20`, `192.168.169.1`
- Each `route get` line `via` its own modem:

```
129.237.161.212 from 192.168.168.250 via 192.168.168.20 dev ethX table modem5g
129.237.161.212 from 192.168.169.250 via 192.168.169.1 dev ethX table modem4g
129.237.161.212 from 192.168.1.250 via 192.168.1.1 dev eth0 table modemstarlink
```

- All three pings work.

If a link is missing, see section 10.

## 6. Server setup

On the server (`129.237.161.212`), one iperf3 server per link:

```bash
iperf3 -s -p 5201 -D     # 5G
iperf3 -s -p 6201 -D     # 4G
iperf3 -s -p 7201 -D     # Starlink
```

Ports 5202, 6202, 7202 (delay) only need to be open in the firewall; nothing listens on them. The server accepts one client per iperf3 port.

## 7. Before each run: public IPs and checks

**Get the three public IPs and send them to the server admin to open the ports (5G → 5201, 5202 · 4G → 6201, 6202 · Starlink → 7201, 7202). They can change between runs** (modem reconnect, new SIM).

```bash
for L in "5G:192.168.168.250:5201,5202" "4G:192.168.169.250:6201,6202" "Starlink:192.168.1.250:7201,7202"; do
  n=${L%%:*}; r=${L#*:}; s=${r%%:*}; p=${r#*:}
  echo "$n ($s): public IP $(curl -s --interface $s ifconfig.me)  $(curl -s --interface $s ipinfo.io/org)  -> ports $p"
done
```
 
The output looks like this (your IPs will differ):
 
```
5G (192.168.168.250): public IP 12.75.117.133  AS7018 AT&T Enterprises, LLC  -> ports 5201,5202
4G (192.168.169.250): public IP 174.213.208.82  AS6167 Verizon Business  -> ports 6201,6202
Starlink (192.168.1.250): public IP 153.66.251.55  AS14593 Space Exploration Technologies Corporation  -> ports 7201,7202
```
 
Send these three lines to the server admin.
 
The three IPs must be different, and the network names should match each modem's carrier (e.g. AT&T for 5G, Verizon for 4G, SpaceX for Starlink). If two show the same carrier unexpectedly, check which SIM is in which modem.

Then:

```bash
timedatectl status | grep synchronized             # must say: yes
ip route | grep default                            # three routes
pgrep -af logging                                  # must print nothing
timeout 3 bash -c '</dev/tcp/192.168.168.20/23' && echo 5G-TELNET-OPEN || echo 5G-REFUSED
timeout 3 bash -c '</dev/tcp/192.168.169.1/23'  && echo 4G-TELNET-OPEN || echo 4G-REFUSED
```

**Optional quick test** of all three links at once (30 s). Wait ~5 s after it ends before starting the loggers:

```bash
iperf3 -c 129.237.161.212 -p 5201 -B 192.168.168.250 -t 30 --bidir > /tmp/t5g.txt 2>&1 &
iperf3 -c 129.237.161.212 -p 6201 -B 192.168.169.250 -t 30 --bidir > /tmp/t4g.txt 2>&1 &
iperf3 -c 129.237.161.212 -p 7201 -B 192.168.1.250   -t 30 --bidir > /tmp/tsl.txt 2>&1 &
wait
for f in t5g t4g tsl; do echo "== $f"; grep -E 'error|sender|receiver' /tmp/$f.txt; done
```

Each link should show `TX-C` (upload) and `RX-C` (download) sender/receiver lines and no `error`.

## 8. Run the loggers

Run everything **in one terminal**, in this order.

**Environment (every new terminal):**

```bash
source ~/venv-airscope/bin/activate
cd ~/AirScopeData/OnePiLoggingCodes
```

**Run folder** (one per run, named after the start time, with `5g`, `4g`, `sl` inside):

```bash
RUN=logs/$(date +%Y%m%d_%H%M%S); mkdir -p $RUN/{5g,4g,sl}; echo $RUN
```

**5G:**

```bash
D=$RUN/5g; B=192.168.168.250
python3 throughput_logging_v1.py -p 5201 -tag 5g --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 5202 -tag 5g --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 5g -ip 192.168.168.20 -o $D > $D/ran_console.txt 2>&1 &
```

**4G:**

```bash
D=$RUN/4g; B=192.168.169.250
python3 throughput_logging_v1.py -p 6201 -tag 4g --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 6202 -tag 4g --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
python3 RAN_logging_v1.py -tag 4g -ip 192.168.169.1 -o $D > $D/ran_console.txt 2>&1 &
```

**Starlink** (no RAN logger: there is no modem to query):

```bash
D=$RUN/sl; B=192.168.1.250
python3 throughput_logging_v1.py -p 7201 -tag starlink --bind $B --outdir $D > /dev/null 2>&1 &
python3 delay_logging_v1.py -p 7202 -tag starlink --rate 1 --bind $B --outdir $D > /dev/null 2>&1 &
```

**Check after ~15 s:**

```bash
sleep 15; echo "loggers: $(pgrep -fc 'throughput_logging|delay_logging|RAN_logging')"
```

Must say `8`. If a RAN logger is missing, its error is in `$RUN/5g/ran_console.txt` or `$RUN/4g/ran_console.txt`; restart it with its line above.

**Health check, any time during the run:**

```bash
for d in 5g:5G 4g:4G sl:SL; do f=${d%%:*}; U=${d##*:}; echo "$f: UL,DL $(tail -1 $RUN/$f/iperf3_data_*_$U.csv | tr -d '\r' | cut -d, -f5,6)  |  RTT,lost $(tail -1 $RUN/$f/delay_data_*_$U.csv | tr -d '\r' | cut -d, -f6,7)"; done
```

(The CSVs end lines with `\r`; `tr -d '\r'` keeps the output readable.)

## 9. Stop and summarise

```bash
pkill -INT -f 'throughput_logging|delay_logging'; pkill -f RAN_logging; sleep 2
pgrep -af logging || echo "all stopped"
```

`RAN_logging_v1.py` ignores Ctrl-C when started in the background, so it is stopped with `pkill -f RAN_logging`.

**Summary** (in a new terminal, first set `RUN=logs/<folder>` or use the latest: `RUN=$(ls -td logs/2*/ | head -1); RUN=${RUN%/}`):

```bash
for L in 5g:5G 4g:4G sl:SL; do d=${L%%:*}; U=${L##*:}; D=$RUN/$d; echo "== $d"
  tr -d '\r' < $(ls $D/iperf3_data_*_$U.csv) | awk -F, 'NR>1{n++;u+=$5;x+=$6; if($5+0==0&&$6+0==0)z++} END{if(n)printf "throughput %d rows  UL %.1f  DL %.1f Mbps  zero-rows %d\n",n,u/n,x/n,z; else print "throughput: no data"}'
  tr -d '\r' < $(ls $D/delay_data_*_$U.csv) | awk -F, 'NR>1{n++; if($7+0==1)l++; else{s+=$6;k++}} END{if(n)printf "delay %d rows  RTT %.1f ms  lost %d\n",n,(k?s/k:0),l; else print "delay: no data"}'
  ls $D/lte_log_*_$U.txt >/dev/null 2>&1 && echo "RAN servingcell: $(cat $D/lte_log_*_$U.txt | grep -ac servingcell)"
done
```

Expected for a 300 s run: about 300 throughput rows and 300 delay rows per link. `zero-rows` = seconds with no traffic at all; `lost` = delay probes without a reply (each takes 2 s, so a link with losses has fewer delay rows).

## 10. Troubleshooting

**A USB adapter is missing after boot** (only `sl-link` and `5g-link` active; `dmesg` shows `error -71`, `unable to enumerate USB device`). Seen intermittently on our Pi 5 with the 4G adapter.

- **Fix that works:** shut down and **remove the power** for a few seconds, then power up (a cold start). A plain `sudo reboot` does not always help. Replugging the adapter also works.
- **Find the failing bus:** `dmesg | grep -iE 'error -71|unable to enumerate' | tail -3` (`usb 3-2` = bus 3).
- **Software replug** (not yet tested on our Pi): reset that bus's USB controller:

```bash
B=3
dev=$(basename $(readlink -f /sys/bus/usb/devices/usb$B/..))
drv=$(readlink -f /sys/bus/usb/devices/usb$B/../driver)
echo $dev | sudo tee $drv/unbind; sleep 3; echo $dev | sudo tee $drv/bind
sleep 10; ip -br link; nmcli con show --active
```

- **If it keeps happening:** a powered USB hub for the adapters, or a different adapter (e.g. ASIX AX88179). On our Pi, USB port `1-1` failed repeatedly: avoid it.

**An adapter keeps disappearing every few seconds** (`dmesg`: `reset SuperSpeed USB device`): it is in a blue USB 3 port. Move it to a black USB 2 port.

**A link has no connection at all** (`ping` to its modem fails):

- Cable: `ip -br link` must show the port `UP` (not `NO-CARRIER`). Replace the cable if needed.
- Wrong adapter↔modem match: repeat section 3 to see which adapter is on which modem, and fix the MAC: `sudo nmcli con mod 5g-link ethernet.mac-address <MAC>` then `sudo nmcli con up 5g-link`.
- Missing default route: `ip route | grep default` must show all three; bring a profile up with `sudo nmcli con up <name>`.

**A link drops and reconnects** (`dmesg`: `ethX: carrier off ... carrier on`): the Ethernet cable or the modem's port. Replace the cable first.

**The Pi has no internet after setup:** check `ip rule` has no `unreachable` lines. If it does, reset the rules:

```bash
sudo nmcli con mod 5g-link ipv4.routing-rules "priority 1101 from 192.168.168.250 table 101"
sudo nmcli con mod 4g-link ipv4.routing-rules "priority 1102 from 192.168.169.250 table 102"
sudo nmcli con mod sl-link ipv4.routing-rules "priority 1103 from 192.168.1.250 table 103"
sudo nmcli con up 5g-link; sudo nmcli con up 4g-link; sudo nmcli con up sl-link
```

**iperf error `Cannot assign requested address`:** that link's Pi address is gone (adapter or profile down). See "A USB adapter is missing" above.

**A RAN logger exits right after starting:** run it once in the foreground to see the error, e.g. `python3 RAN_logging_v1.py -tag 4g -ip 192.168.169.1 -o $RUN/4g`. Usual causes: telnet off on the modem, the environment not activated.

**Low throughput on one link:** check the modem's web Status page (RSRP, SINR, technology, carrier) and compare with a phone speed test on the same carrier at the same spot. Indoors, 5G can be very weak.

### Changing or removing a static IP later

**Skip this during setup.** Use it only if something has to change later.

**Change an address** (e.g. `.250` is in use). Example for 5G, moving to `.240`:

```bash
sudo nmcli con mod 5g-link ipv4.addresses 192.168.168.240/24 \
  ipv4.routing-rules "priority 1101 from 192.168.168.240 table 101"
sudo nmcli con up 5g-link
```

Use the new address in `--bind` too. For 4G use `4g-link`, table `102`, priority `1102`; for Starlink `sl-link`, table `103`, priority `1103`.

**Replace an adapter:** `sudo nmcli con mod 4g-link ethernet.mac-address <NEW-MAC>` then `sudo nmcli con up 4g-link`.

**Delete a link's profile** (no longer used, or redo its setup from scratch):

```bash
sudo nmcli con delete 5g-link
```

## 11. Output files and notes

| File | Contents |
|---|---|
| `iperf3_data_DD_MM_YY_HHMMSS_<TAG>.csv` | `unix_time, Date, Time, link, UL_Mbps, DL_Mbps` |
| `iperf3_log_..._<TAG>.txt` | Raw iperf3 output |
| `delay_data_..._<TAG>.csv` | `unix_time, Date, Time, link, seq, rtt_ms, lost` |
| `lte_log_..._<TAG>.txt` | Raw modem output (RAN + GPS); 4G and 5G only |
| `ran_console.txt` | RAN logger messages (errors, if any) |

`<TAG>` is `5G`, `4G` or `SL`. Same files and columns as single-link runs, so processing is unchanged.

- `129.237.161.212` is the default server in the throughput and delay scripts. Add `-s <IP>` only if the server changes.
- The throughput and delay loggers take `--bind <Pi address>` to use one modem; without it they behave as before.
- The iperf3 server accepts one client per port. Do not test a port or run a separate iperf3 right before starting the throughput logger, or the server resets the connection. The loggers retry automatically.
- Throughput is not rate-capped; all SIMs use data at the same time. A cap: add `--bitrate 10M` to a throughput logger.
- **`--bidir` on a weak link:** the upload fills the modem's uplink and delays the download's acknowledgements, so the measured download can be far below what the link can do (seen on weak indoor 5G: 9 Mbps up, 0.2 Mbps down). Keep this in mind when comparing links.
- The pMLTE (4G) answers RAN queries more slowly while it carries a lot of traffic (about 0.25 RAN reports/s at ~80 Mbps total, vs 0.6–0.85 at lower load). Capping 4G throughput gives more RAN samples.
- 5G is non-standalone: NR attaches only while traffic is flowing, and needs a usable LTE anchor.
- The delay logger logs a probe as lost (`lost=1`, empty RTT) when the link is down or its address is gone.
- If a cable is pulled mid-run, that link's loggers keep retrying and recover when it is back; the other links are not affected.

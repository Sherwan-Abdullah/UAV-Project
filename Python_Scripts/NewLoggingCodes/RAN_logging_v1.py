import argparse
import asyncio
import os
import telnetlib3
import nest_asyncio
import datetime
import time

#   python3 RAN_logging_v1.py -tag 5g -ip 192.168.168.1
#   python3 RAN_logging_v1.py -tag 4g -ip 192.168.168.2
ap = argparse.ArgumentParser()
ap.add_argument("-tag", "--tag", required=True,
                choices=["4g", "5g", "starlink"], help="which modem")
ap.add_argument("-ip", "--ip", default="192.168.168.1",
                help="modem telnet IP (each modem has its own)")
ap.add_argument("-port", "--port", type=int, default=23, help="modem telnet port")
ap.add_argument("-o", "--outdir", default=".", help="where to write the log")
args = ap.parse_args()

TAGS = {"4g": "4G", "5g": "5G", "starlink": "SL"}
tag = TAGS[args.tag]

# One file per run, named with the start time, so running it again never
# overwrites the previous flight and all three modems can be copied into the
# same folder without clobbering each other.
now = datetime.datetime.now()
stamp = now.strftime("%d_%m_%y_%H%M%S")
os.makedirs(args.outdir, exist_ok=True)
filename = os.path.join(args.outdir, f"lte_log_{stamp}_{tag}.txt")

async def shell(reader, writer):
    while True:
        outp = await reader.read(1024)
        if not outp:
            break

        # Get current date/time and Unix timestamp
        now = datetime.datetime.now()
        date_time = now.strftime("%Y/%b/%d %H:%M:%S")
        unix_time = int(time.time())

        # display all server output
        print(outp, flush=True)

        # write server output to txt
        with open(filename, 'a') as file:
            file.write(f"{date_time} | Unix: {unix_time}\n")
            file.write(outp)

        # commands to run and get output of the radio connection from the modem

        if 'UserDevice login:' in outp:
            writer.write('admin') # user name
            writer.write('\r\n')

        elif 'Password:' in outp:
            writer.write('Abcd@12345') # the password
            writer.write('\r\n')

        elif 'UserDevice' in outp:
            writer.write('AT+MGPSNMEA') # extract the GPS locaion and date_time information
            writer.write('\r\n')
            writer.write('AT+MMSVRCELL') # extract the serving cell parameters
            writer.write('\r\n')
            writer.write('AT+MMNEBCELL') # extract the Neighbor cells parameters
            writer.write('\r\n')
            if args.tag == '5g':             # pMLTE rejects AT+MMBAND
                writer.write('AT+MMBAND')
                writer.write('\r\n')



    # EOF
    print()

async def main():
    print(f"{tag} @ {args.ip}:{args.port} -> {filename}   (ctrl-C to stop)", flush=True)
    # Test after X seconds to be sure that the pMLTE is started and the connection is ready
    await asyncio.sleep(0) # seconds to wait before connecting (was 300)
    reader, writer = await telnetlib3.open_connection(args.ip, args.port, shell=shell)
    await writer.protocol.waiter_closed

if __name__ == '__main__':
    nest_asyncio.apply()
    asyncio.run(main())

"""Interactive setup, pairing and hardware checks over native USB."""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

import serial
from serial.tools import list_ports

from gateway.profile import prepare_profile
from gateway.protocol import DEVICE_PATTERN, encode, register_device
from gateway.usb import BAUD, Frames
from .launch import launch

PROJECT = Path(__file__).resolve().parents[1]
FIRMWARE = PROJECT / "release" / "firmware"


def choose_port():
    ports = sorted(list_ports.comports())
    if not ports:
        print("No serial ports detected. Check the USB data cable and native USB socket.")
    for index, port in enumerate(ports, 1):
        print(f"  {index}. {port.device}  {port.description}")
    default = ports[0].device if len(ports) == 1 else ""
    prompt = f"Port number or device name [{default}]: " if default else "Port number or device name: "
    selected = input(prompt).strip() or default
    if selected.isdecimal() and 1 <= int(selected) <= len(ports):
        return ports[int(selected) - 1].device
    if selected:
        return selected
    raise ValueError("Select the port for the ESP32-S3.")


def configure(port, device_id=None, anode=False, light_inverted=False, interactive=False):
    with serial.Serial(port, BAUD, timeout=0.25, write_timeout=2) as connection:
        frames = Frames()
        deadline = time.monotonic() + 8
        identity = None
        while time.monotonic() < deadline and identity is None:
            connection.write(b"\nHELLO\n")
            for line in frames.feed(connection.read(512)):
                match = re.fullmatch(rb"TRUST USB 2 ([a-z0-9-]+)", line)
                if match:
                    identity = match[1].decode()
                    break
        if identity is None:
            raise RuntimeError("The ESP32 did not answer. Select its normal USB port and flash the USB dashboard firmware first.")
        proposed = identity if identity != "-" else "esp32-lab"
        if interactive:
            device_id = input(f"Device name [{proposed}]: ").strip() or proposed
            anode = input("RGB common type [C] cathode, [A] anode: ").strip().lower() == "a"
            light_inverted = input("Did covering the photoresistor increase its raw ADC reading? [y/N]: ").lower().strip() == "y"
        device_id = device_id or proposed
        if not re.fullmatch(DEVICE_PATTERN, device_id):
            raise ValueError("Use lowercase letters, digits and hyphens for the device name.")
        profile = prepare_profile()
        if identity == "-" and (profile / "devices" / (device_id + ".json")).is_file():
            raise ValueError("Choose a fresh name for an unpaired board, for example esp32-lab-2.")
        record = register_device(profile, device_id, "hardware")
        message = encode({"device": device_id, "key": record["key"],
                          "common_anode": anode, "light_inverted": light_inverted})
        connection.write(b"CONFIG " + message + b"\n")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            for line in frames.feed(connection.read(512)):
                if line == b"CONFIG OK":
                    print(f"Paired {device_id} over {port}.", flush=True)
                    return device_id
                if line == b"CONFIG ERROR":
                    raise RuntimeError("The ESP32 could not save the pairing.")
        raise RuntimeError("The ESP32 did not confirm the pairing.")


def flash(port, profile):
    files = FIRMWARE / profile
    args = [sys.executable, "-m", "esptool", "--chip", "esp32s3", "--port", port,
            "--baud", "115200", "write-flash", "--flash-size", "16MB", "--flash-mode", "keep"]
    for offset, path in (("0x0", files / "bootloader.bin"), ("0x8000", files / "partitions.bin"),
                         ("0xe000", FIRMWARE / "boot_app0.bin"), ("0x10000", files / "firmware.bin")):
        if not path.is_file():
            raise FileNotFoundError(f"Missing firmware image: {path}")
        args.extend((offset, str(path)))
    print("Leave module wires disconnected while flashing. Use the ESP32-S3 native USB connector.", flush=True)
    subprocess.run(args, cwd=PROJECT, check=True)
    print("Upload complete. If the COM number changed, select the newly listed port.")


def monitor(port, test_command=""):
    print("Close this monitor before opening another serial program. Ctrl+C returns to the menu.")
    with serial.Serial(port, BAUD, timeout=0.25, write_timeout=2) as connection:
        if test_command:
            connection.write(test_command.encode("ascii") + b"\n")
        frames = Frames()
        try:
            while True:
                for line in frames.feed(connection.read(512)):
                    print(line.decode("utf-8", errors="replace"), flush=True)
        except KeyboardInterrupt:
            pass


def menu():
    while True:
        print("\nTrust Issues\n"
              "  1. Upload standalone hardware test\n"
              "  2. Read hardware test over USB\n"
              "  3. Upload dashboard firmware\n"
              "  4. Pair ESP32 and open dashboard\n"
              "  5. Open dashboard with a paired board\n"
              "  Q. Exit")
        option = input("Choose an option: ").strip().lower()
        if option in ("q", ""):
            return
        if option not in ("1", "2", "3", "4", "5"):
            continue
        try:
            port = choose_port()
            if option in ("1", "3"):
                flash(port, "hardware-test" if option == "1" else "usb-gateway")
            elif option == "2":
                test_command = input("RGB cycle: A = verified common anode, C = verified common cathode, Enter = disabled: ").strip().lower()
                monitor(port, test_command if test_command in ("a", "c") else "")
            else:
                if option == "4":
                    configure(port, interactive=True)
                launch("usb", port=port)
                return
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
            print(f"Could not finish: {error}")
            print("Close other serial programs. If the uploader cannot connect, hold BOOT, tap RESET and select the new port.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="Native USB serial port. Omit to open the setup menu.")
    parser.add_argument("--device")
    parser.add_argument("--common-anode", action="store_true")
    parser.add_argument("--light-inverted", action="store_true")
    args = parser.parse_args()
    if args.port:
        configure(args.port, args.device, args.common_anode, args.light_inverted)
    else:
        menu()


if __name__ == "__main__":
    main()

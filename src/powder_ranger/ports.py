#!/usr/bin/env python3
"""
Serial port mapping for the dosing scripts.

The dosing scripts need three serial devices: the CNC (Grbl), the Sartorius
balance and the Arduino dosing head. Instead of hard-coding their paths, run

    python -m powder_ranger.ports --output examples/ports.yaml

once (and again whenever the USB wiring changes). It identifies each device by
its USB vendor/product ID, as reported by the operating system, and writes a
YAML file like:

    cnc: /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
    balance: /dev/serial/by-id/usb-Prolific_Technology_Inc._USB-Serial_Controller_...
    arduino: /dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_...

Detection never opens a port and never sends anything to a device. A device it
cannot identify is written as null: fill it in by hand (`--list` shows every
serial device with its IDs).

The scripts load the file with `resolve_ports()`, which also accepts
per-device overrides from the command line.
"""

import argparse
import glob
import os
import sys

import yaml
import serial.tools.list_ports

# Devices the dosing scripts need, in the order they are reported.
ROLES = ("cnc", "balance", "arduino")

ROLE_LABELS = {
    "cnc": "CNC (Grbl)",
    "balance": "Sartorius balance",
    "arduino": "Arduino dosing head",
}

# USB (vendor_id, product_id) per role; product_id None matches any product.
# CNC: Genmitsu boards use a WCH (vendor 1a86) USB-serial chip, e.g. CH340.
# Balance: connected through a Prolific PL2303 USB-RS232 adapter.
# Arduino: genuine boards (Arduino LLC / Arduino SRL vendor IDs).
# An Arduino clone with a CH340 chip looks the same as the CNC: detection then
# finds two CNC candidates, leaves both roles unset, and they have to be filled
# in by hand.
USB_IDS = {
    "cnc": [(0x1A86, None)],
    "balance": [(0x067B, None)],
    "arduino": [(0x2341, None), (0x2A03, None)],
}

BY_ID_DIR = "/dev/serial/by-id"


def _matches(port_info, role):
    vid, pid = getattr(port_info, "vid", None), getattr(port_info, "pid", None)
    return vid is not None and any(
        vid == want_vid and (want_pid is None or pid == want_pid)
        for want_vid, want_pid in USB_IDS[role]
    )


def stable_path(device):
    """Return the /dev/serial/by-id/ link for device if there is one, else device.

    by-id paths don't change with plug-in order, unlike /dev/ttyUSB*.
    """
    target = os.path.realpath(device)
    for link in sorted(glob.glob(os.path.join(BY_ID_DIR, "*"))):
        if os.path.realpath(link) == target:
            return link
    return device


def describe(port_info):
    """One-line description of a serial device, with its USB IDs."""
    if getattr(port_info, "vid", None) is not None:
        ids = f"{port_info.vid:04x}:{port_info.pid or 0:04x}"
    else:
        ids = "no USB IDs"
    return f"{port_info.device}  [{ids}]  {port_info.description or ''}".rstrip()


def detect_ports(port_infos=None):
    """Match serial devices to roles by USB ID, without opening any port.

    Returns (ports, problems): ports maps each role to a path or None;
    problems lists human-readable reasons a role was left as None.
    """
    if port_infos is None:
        port_infos = list(serial.tools.list_ports.comports())

    ports, problems = {}, []
    for role in ROLES:
        found = [p for p in port_infos if _matches(p, role)]
        if len(found) == 1:
            ports[role] = stable_path(found[0].device)
            continue
        ports[role] = None
        if not found:
            problems.append(f"{ROLE_LABELS[role]}: no matching device found.")
        else:
            hint = " (an Arduino clone with a CH340 chip looks like the CNC)" if role == "cnc" else ""
            problems.append(
                f"{ROLE_LABELS[role]}: several matching devices "
                f"({', '.join(p.device for p in found)}); can't tell which one{hint}."
            )
    return ports, problems


def write_ports_file(path, ports):
    """Write the role -> port mapping to a YAML file."""
    lines = [
        "# Serial ports for the dosing scripts (CNC, balance, Arduino dosing head).",
        "# Written by: python -m powder_ranger.ports",
        "# A null entry was not detected: replace it with the device path by hand.",
    ]
    lines += [f"{role}: {yaml.safe_dump(ports.get(role), default_flow_style=True).splitlines()[0]}"
              for role in ROLES]
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def load_ports_file(path):
    """Read a ports file; returns {role: path or None}. Exits with a clear message if invalid."""
    try:
        with open(path) as f:
            data = yaml.safe_load(f)
    except OSError as e:
        raise SystemExit(f"Could not read ports file {path}: {e}")
    except yaml.YAMLError as e:
        raise SystemExit(f"Ports file {path} is not valid YAML: {e}")
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise SystemExit(f"Ports file {path} must contain key: value pairs ({', '.join(ROLES)}).")
    unknown = [k for k in data if k not in ROLES]
    if unknown:
        raise SystemExit(f"Ports file {path}: unknown keys {unknown}. Expected: {', '.join(ROLES)}.")
    bad = [k for k, v in data.items() if v is not None and not isinstance(v, str)]
    if bad:
        raise SystemExit(f"Ports file {path}: values must be device paths: {bad}")
    return {role: data.get(role) for role in ROLES}


def resolve_ports(ports_file, overrides=None):
    """Return {role: port} for every role, checked to exist and be distinct.

    Ports come from ports_file; non-None entries in overrides (e.g. from
    --cnc-port) take precedence. Exits with a clear message, before anything
    is opened, if a port is missing, not present, or shared by two roles.
    """
    overrides = {k: v for k, v in (overrides or {}).items() if v}
    if all(role in overrides for role in ROLES):
        ports = {}
    elif os.path.exists(ports_file):
        ports = load_ports_file(ports_file)
    else:
        raise SystemExit(
            f"Ports file {ports_file} not found. Create it with:\n"
            f"  python -m powder_ranger.ports --output {ports_file}"
        )
    ports.update(overrides)

    unset = [role for role in ROLES if not ports.get(role)]
    if unset:
        raise SystemExit(
            f"No port set for: {', '.join(ROLE_LABELS[r] for r in unset)}. "
            f"Fill it in in {ports_file}, or pass it on the command line."
        )
    missing = [f"  {ROLE_LABELS[r]}: {ports[r]}" for r in ROLES if not os.path.exists(ports[r])]
    if missing:
        raise SystemExit(
            "Serial port(s) not found:\n" + "\n".join(missing)
            + "\nCheck the device is plugged in and powered, then re-run "
              "`python -m powder_ranger.ports` (or `ls -l /dev/serial/by-id/`)."
        )
    real = [os.path.realpath(ports[r]) for r in ROLES]
    if len(set(real)) != len(real):
        raise SystemExit(f"Two devices resolve to the same serial port: {ports}")
    return {role: ports[role] for role in ROLES}


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m powder_ranger.ports",
        description="Detect the CNC, balance and Arduino serial ports by USB ID and write "
                    "them to a YAML file for the dosing scripts. Never opens a port.",
    )
    parser.add_argument("--output", default="ports.yaml",
                        help="YAML file to write (default: ports.yaml in the current directory)")
    parser.add_argument("--list", action="store_true",
                        help="Only list serial devices with their USB IDs; write nothing")
    args = parser.parse_args(argv)

    port_infos = list(serial.tools.list_ports.comports())
    print("Serial devices:")
    for p in port_infos:
        print(f"  {describe(p)}")
    if not port_infos:
        print("  (none)")
    if args.list:
        return 0

    ports, problems = detect_ports(port_infos)
    write_ports_file(args.output, ports)
    print(f"\nWrote {args.output}:")
    for role in ROLES:
        print(f"  {role}: {ports[role]}")
    if problems:
        print("\nNot detected (set by hand in the file):")
        for p in problems:
            print(f"  {p}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

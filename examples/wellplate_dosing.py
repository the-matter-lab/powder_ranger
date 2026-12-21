#!/usr/bin/env python3
"""
Demo: putting together the entire script
"""

import argparse
import csv
import logging
import os
import re

import serial
import time

from matterlab_balances import SartoriusBalance

from powder_ranger import CNC_Controller, load_config
from powder_ranger.ports import resolve_ports
from powder_ranger.wellplate import load_well_params, well_to_coords

# Serial ports (CNC, balance, Arduino) are read from this file. Create it with:
#   python -m powder_ranger.ports --output examples/ports.yaml
DEFAULT_PORTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ports.yaml")

# Well plate geometry file (see the comments inside it for what each value means).
DEFAULT_WELL_PARAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "well_params.yaml")

# Dosing plan: CSV with columns Well, Mass (g), mass_per_rev (g/rev, first row only).
DEFAULT_DOSES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "doses.csv")


def str_to_bool(value):
    """argparse type for True/False flags (accepts true/false, yes/no, 1/0, any case)."""
    v = str(value).strip().lower()
    if v in ("true", "yes", "1"):
        return True
    if v in ("false", "no", "0"):
        return False
    raise argparse.ArgumentTypeError(f"expected True or False, got {value!r}")


def load_doses(path):
    """Return ([(well, mass_g), ...], mass_per_rev) from the dosing CSV, or exit with a clear message."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:  # utf-8-sig: tolerate Excel's BOM
            reader = csv.DictReader(f)
            header = [h.strip() for h in (reader.fieldnames or [])]
            if header != ["Well", "Mass", "mass_per_rev"]:
                raise SystemExit(f"Doses file {path}: header must be exactly Well,Mass,mass_per_rev (got {header})")
            rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in reader]
    except OSError as e:
        raise SystemExit(f"Could not read doses file {path}: {e}")

    rows = [r for r in rows if r["Well"] or r["Mass"] or r["mass_per_rev"]]  # skip blank lines
    if not rows:
        raise SystemExit(f"Doses file {path} has no wells.")
    mpr = [r["mass_per_rev"] for r in rows if r["mass_per_rev"]]
    if len(mpr) != 1 or not rows[0]["mass_per_rev"]:
        raise SystemExit(f"Doses file {path}: mass_per_rev must be filled in on the first row only (found {mpr}).")

    def positive(value, what):
        try:
            x = float(value)
        except ValueError:
            x = 0
        if x <= 0:
            raise SystemExit(f"Doses file {path}: {what} must be a positive number (got {value!r}).")
        return x

    mass_per_rev = positive(mpr[0], "mass_per_rev")
    doses = []
    for r in rows:
        well = r["Well"].upper()
        if not re.fullmatch(r"[A-Z][0-9]+", well) or int(well[1:]) < 1:
            raise SystemExit(f"Doses file {path}: bad well name {r['Well']!r} (expected e.g. A1, B12).")
        doses.append((well, positive(r["Mass"], f"Mass for {well}")))
    wells = [w for w, _ in doses]
    dupes = sorted({w for w in wells if wells.count(w) > 1})
    if dupes:
        raise SystemExit(f"Doses file {path}: wells listed more than once: {dupes}")
    return doses, mass_per_rev


def move_CNC(controller,well_string,target_z,well_params) -> None:

    target_x, target_y = well_to_coords(well_string,well_params)

    # Safety check for coordinate input

    if not controller.coordinates_within_bounds(target_x, target_y):
        raise SystemExit(
            f"Target XY out of bounds: X={target_x}, Y={target_y}. "
            f"Check `src/powder_ranger/cnc_settings.yaml` for the configured model."
        )

    # Clamp Z to configured bounds for safety.
    target_z = max(controller.Z_LOW_BOUND, min(target_z, controller.Z_HIGH_BOUND))

    print(f"Moving to well {well_string}")
    print(f"Computed coordinates are: X={target_x}, Y={target_y}, Z={target_z}")
    controller.move_to_point(target_x, target_y)
    controller.move_to_height(target_z)

    # `move_to_point()` only buffers G-code; it may refuse out-of-bounds without queuing moves.
    if not getattr(controller, "gcode", "").strip():
        raise SystemExit(
            "No movement queued. Check target coordinates/bounds "
            "(see cnc_settings.yaml for the configured model)."
        )

    controller.execute_movement()
    print("Move completed.")

    coords = controller.read_coordinates()
    if coords:
        print(
            f"Reported internal coordinates: X={coords['X']}, Y={coords['Y']}, Z={coords['Z']}"
        )


def bal_stable_reading(bal, stability_threshold=0.005, poll_interval=0.5, initial_wait=2,timeout_threshold=7):
    """
    - Function for balance
    - Waits for initial_wait time
    - Checks scale every poll_interval until 2 consecutive readings are withing stability_threshold
    - Returns a stable reading

    """
    wait_time = 0 # tracking no. of times waited
    time.sleep(initial_wait)
    
    # small loop to catch IndexError caused by attempting to read too quickly after taring
    # This may in the future be removed.
    for _ in range(20):
        try:
            previous_reading = bal.weigh()
            # if isinstance(previous_reading, float):
            break
        except IndexError:
            time.sleep(0.75)
            continue
    else:
        raise RuntimeError("Weighing scale gives persistent empty values")

    while True:

        time.sleep(poll_interval)
        current_reading = bal.weigh()
        wait_time += poll_interval

        if abs(current_reading - previous_reading) < stability_threshold:
            return current_reading

        if wait_time > timeout_threshold:
            return -100 # return mass = -100 when timeout, for tracking purposes
            # may modify to still return a balance reading if that's better

        previous_reading = current_reading



def dose_well(doser,bal,target_mass,dosing_mode,neg_tol,mass_per_rev):
    """
    doser is the serial port I think 
    """
    if dosing_mode == "simple":

        tpr = 2 # we usually just use this value
        # simple dosing here, just do one calc
        degrees_to_turn = 360*(target_mass/mass_per_rev)

        write_packet = f"angle {round(degrees_to_turn)}\n".encode("utf-8")
        doser.write(write_packet)
        time.sleep(0.2)
        doser.write(b"run\n")
        doser.flush()

        # wait for the dispense to finish
        time.sleep(tpr*(target_mass/mass_per_rev)+1)

        # I guess read the balance here?
        # get stable reading with higher tolerance

        # bal_reading = -100
        # while bal_reading == -100:
        #     bal_reading = bal_stable_reading(bal, stability_threshold=0.007, poll_interval=0.5, initial_wait=1,timeout_threshold=7)
        
        # current issue: the balance sometimes takes forever to tare, and we need to account for that 
        return None

    elif dosing_mode == "dynamic":

        tpr = 2 # we usually just use this value
        angle_scaling = 0.8
        min_angle = 5

        # measure the current mass
        current_mass = -100
        while current_mass == -100:
            current_mass = bal_stable_reading(bal, stability_threshold=0.005, poll_interval=0.5, initial_wait=2,timeout_threshold=15)

        # loop for computing mass difference and adjusting rotation angle
        while current_mass < target_mass - neg_tol:

            rem_mass = target_mass - current_mass
            angle_needed = 360*(rem_mass/mass_per_rev)
            angle_scaled = angle_scaling*angle_needed
            angle_send = round(max([min_angle,angle_scaled]))

            doser.write(f"angle {angle_send}\n".encode('utf-8'))
            time.sleep(0.2)
            doser.write("run\n".encode('utf-8'))
            doser.flush()

            stabl_flag = -100
            while stabl_flag == -100:
                stabl_flag = bal_stable_reading(bal, stability_threshold=0.0075, poll_interval=0.5, initial_wait=2,timeout_threshold=15)
            current_mass = stabl_flag
            print(f"Current mass: {current_mass}")

    else:
        print("Dosing mode should be either \"static\" or \"dynamic\"")
        return None

    # maybe we return the mass. maybe not. 

def main() -> None:

    # Logging admin 
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    #  **** Set up for CNC ****
    parser = argparse.ArgumentParser(description="Dose powder into wells with the CNC gantry and Arduino dosing head.")
    parser.add_argument(
        "--model",
        default="Genmitsu 4040 PRO",
        help="Model key from cnc_settings.yaml (default: Genmitsu 4040 PRO)",
    )
    parser.add_argument("--ports-file", default=DEFAULT_PORTS_FILE,
                        help="YAML file with the cnc, balance and arduino serial ports "
                             "(written by `python -m powder_ranger.ports`)")
    parser.add_argument("--cnc-port", help="CNC (Grbl) serial port (overrides the ports file)")
    parser.add_argument("--balance-port", help="Sartorius balance serial port (overrides the ports file)")
    parser.add_argument("--arduino-port", help="Arduino dosing head serial port (overrides the ports file)")
    parser.add_argument("--well-params", default=DEFAULT_WELL_PARAMS,
                        help="YAML file with plate geometry and dosing heights")
    parser.add_argument("--doses", default=DEFAULT_DOSES,
                        help="CSV with columns Well, Mass (g), mass_per_rev (g/rev, first row only)")
    parser.add_argument("--home-before", type=str_to_bool, nargs="?", const=True, default=False,
                        help="Home the gantry before dosing starts: --home-before or --home-before True "
                             "(default: False, no homing)")
    args = parser.parse_args()

    # Load plate geometry before touching any hardware, so a bad file stops the run early.
    well_params = load_well_params(args.well_params)
    print(f"Well params from {args.well_params}: {well_params}")
    pre_dose_height = well_params["pre_dose_height"]  # Z for travelling over / taring at a well
    dosing_height = well_params["dosing_height"]      # Z while dispensing into a well
    doses, mass_per_rev = load_doses(args.doses)
    print(f"Doses from {args.doses}: {doses}, mass_per_rev = {mass_per_rev} g/rev")

    # Check every port exists before touching any hardware, so a missing
    # device (e.g. unplugged Arduino) stops the run before anything moves.
    ports = resolve_ports(args.ports_file, {
        "cnc": args.cnc_port, "balance": args.balance_port, "arduino": args.arduino_port,
    })

    cnc_port = ports["cnc"]
    print(f"CNC gantry on {cnc_port}")

    cfg = load_config("cnc_settings.yaml", args.model)
    # Check every well in the doses file is reachable before anything moves.
    b = cfg["controller"]
    unreachable = [(w, well_to_coords(w, well_params)) for w, _ in doses
                   if not (b["x_low_bound"] <= well_to_coords(w, well_params)[0] <= b["x_high_bound"]
                           and b["y_low_bound"] <= well_to_coords(w, well_params)[1] <= b["y_high_bound"])]
    if unreachable:
        raise SystemExit(f"Wells outside CNC XY bounds (well, (X, Y)): {unreachable}")
    # **** CNC setup end ****

    # *** Setup for weighing scale ***
    balance_port = ports["balance"]
    print(f"Balance on {balance_port}")
    bal = SartoriusBalance(com_port=balance_port)
    bal.tare()
    print(f"\nConnect and tare balance on port {balance_port}")
    # *** Weighing scale setup end ***


    # Initialize CNC controller
    controller = CNC_Controller(port=cnc_port, config=cfg)

    # Wellplate parameters (well_params) are loaded from --well-params at startup;
    # see well_params.yaml for what each value means.

    """
    ***Arduino setup***
    """
    print(f"Arduino on {ports['arduino']}")
    ser = serial.Serial(ports["arduino"], baudrate=9600, timeout=0.2)

    # serial port admin
    try:
        ser.setDTR(False)
        ser.setRTS(False)
    except Exception:
        print("issue with setDTR and setRTS")
        pass

    # The Uno resets when the port opens; commands sent before its "Start!" are lost.
    boot = ""
    boot_end = time.monotonic() + 8
    while "Start!" not in boot and time.monotonic() < boot_end:
        boot += ser.read_all().decode("utf-8", errors="replace")
        time.sleep(0.05)

    ser.write(b"tpr 2\n")
    ser.flush()
    time.sleep(0.5)
    reply = ser.read_all().decode("utf-8", errors="replace")
    if "Setting TPR = 2" not in reply:
        ser.close()
        raise SystemExit(f"Arduino did not confirm tpr 2 (boot: {boot!r}, reply: {reply!r})")

    # Homing is opt-in, and happens only after all setup checks have passed.
    if args.home_before:
        print("Homing CNC axes ...")
        controller.home_xyz()
        print("CNC homing completed.")
    else:
        print("Skipping CNC homing (pass --home-before True to home first)")

    # Lift Z (only ever up, never down) to pre_dose_height before any X/Y move,
    # because move_CNC moves X/Y first and would otherwise sweep at the starting height.
    start = controller.read_coordinates()
    if start is None:
        ser.close()
        raise SystemExit("Could not read CNC position; not moving.")
    if start["Z"] < pre_dose_height:
        print(f"Lifting Z from {start['Z']} to {pre_dose_height} before moving X/Y")
        controller.move_to_height(pre_dose_height)
        controller.execute_movement()



    _=input("check that wellplate is rested firmly on scale module")

    # tare and then wait for stabilised balance reading
    time.sleep(3)

    bal.tare()
    time.sleep(1)
    bal_tag = -100 # flag value for non stabilized scale reading
    while bal_tag == -100:
        bal_tag = bal_stable_reading(bal)
        # time.sleep(1)


    """
    *****************************************
    * Moving CNC and dosing into wells here *
    *****************************************
    """
    
    all_masses = []
    all_wells = [well for well, _ in doses]

    for well_name, target_mass in doses:

        # move to the well's pre-dosing position
        move_CNC(controller,well_name,pre_dose_height,well_params)

        # tare at the pre-dosing height
        bal.tare()

        # even after tare, we need to ensure that the balance reading is stable.
        _ = bal_stable_reading(bal, stability_threshold=0.01, poll_interval=0.5, initial_wait=2,timeout_threshold=20)

        move_CNC(controller,well_name,dosing_height,well_params)

        """The dosing code will go here. Tolerance for dosing process should be adjusted higher"""
        print("Sending run to arduino")

        dose_well(ser,bal,target_mass=target_mass,dosing_mode="dynamic",neg_tol=0.005,mass_per_rev=mass_per_rev)


        move_CNC(controller,well_name,pre_dose_height,well_params)

        # get a reading here with a decent tolerance, like 5 mgs
        well_mass = bal_stable_reading(bal, stability_threshold=0.005, poll_interval=0.5, initial_wait=2,timeout_threshold=7)
        all_masses.append(well_mass)
        # print(f"Mass : {well_mass}")

    ser.close()

    move_CNC(controller,well_name,-5,well_params)


    print("Masses dispensed")
    for i in range(len(all_wells)):
        print(f"{all_wells[i]} | {all_masses[i]}")


if __name__ == "__main__":
    main()

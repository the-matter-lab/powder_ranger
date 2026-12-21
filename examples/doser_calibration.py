#!/usr/bin/env python3
"""
Example: flow rate calibration for the Arduino dosing head.
Measures the mass dispensed per revolution (g/rev) into one well or container.
"""
import argparse
import logging
import os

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


def str_to_bool(value):
    """argparse type for True/False flags (accepts true/false, yes/no, 1/0, any case)."""
    v = str(value).strip().lower()
    if v in ("true", "yes", "1"):
        return True
    if v in ("false", "no", "0"):
        return False
    raise argparse.ArgumentTypeError(f"expected True or False, got {value!r}")


def ask_for_well(well_params, bounds):
    """Ask on the command line which well to calibrate in.

    Re-asks until the answer is a valid well name whose position is inside the
    CNC's XY bounds; returns the well name, e.g. "B3".
    """
    while True:
        try:
            answer = input("Which well should calibration be done in (e.g. A1)? ").strip().upper()
        except EOFError:
            raise SystemExit("No well given; nothing was moved.")
        try:
            x, y = well_to_coords(answer, well_params)
        except ValueError as e:
            print(f"  {e}. Try again.")
            continue
        if not (bounds["x_low_bound"] <= x <= bounds["x_high_bound"]
                and bounds["y_low_bound"] <= y <= bounds["y_high_bound"]):
            print(f"  Well {answer} is at X={x}, Y={y}, outside the CNC's XY bounds. Try again.")
            continue
        print(f"  Calibrating in well {answer} (CNC X={x}, Y={y}).")
        return answer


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



def main():

    # Logging admin 
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    #  **** Set up for CNC ****
    parser = argparse.ArgumentParser(description="Calibrate the dosing head's mass per revolution.")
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
    parser.add_argument("--home-before", type=str_to_bool, nargs="?", const=True, default=False,
                        help="Home the gantry before calibration starts: --home-before or --home-before True "
                             "(default: False, no homing)")
    args = parser.parse_args()

    # Load plate geometry before touching any hardware, so a bad file stops the run early.
    well_params = load_well_params(args.well_params)
    print(f"Well params from {args.well_params}: {well_params}")
    pre_dose_height = well_params["pre_dose_height"]  # Z while moving over the well
    dosing_height = well_params["dosing_height"]      # Z while dispensing into the well

    # Check every port exists before touching any hardware.
    ports = resolve_ports(args.ports_file, {
        "cnc": args.cnc_port, "balance": args.balance_port, "arduino": args.arduino_port,
    })

    cnc_port = ports["cnc"]
    print(f"CNC gantry on {cnc_port}")

    cfg = load_config("cnc_settings.yaml", args.model)
    # **** CNC setup end ****

    # Ask which well to calibrate in, before any device is opened.
    well = ask_for_well(well_params, cfg["controller"])

    # *** Setup for weighing scale ***
    balance_port = ports["balance"]
    print(f"Balance on {balance_port}")
    bal = SartoriusBalance(com_port=balance_port)
    bal.tare()
    print(f"\nConnect and tare balance on port {balance_port}")
    # *** Weighing scale setup end ***


    # Initialize CNC controller
    controller = CNC_Controller(port=cnc_port, config=cfg)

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

    _ = input(f"Check that the plate is on the scale for calibration in well {well}, then press Enter")

    # Calibration:
    # - pre-load: turn 360 degrees at a time until the balance reads a nonzero mass,
    #   then turn 1 more round as a buffer
    # - then weigh_iters times: stable reading, turn 1 round, stable reading, log the difference
    weigh_iters = 10

    # move to the well's pre-dosing position and tare there
    move_CNC(controller, well, pre_dose_height, well_params)
    bal.tare()
    time.sleep(3)

    move_CNC(controller, well, dosing_height, well_params)

    bal_reading = bal_stable_reading(bal, stability_threshold=0.005, poll_interval=0.5, initial_wait=2,timeout_threshold=7)
    # ser.write(b"angle 180\n")

    print("**********\nPre-loading\n*************")
    while bal_reading < 0.01:
        ser.write(b"angle 360\n")    
        time.sleep(0.1)
        ser.write(b"run\n")
        ser.flush()
        bal_reading = bal_stable_reading(bal, stability_threshold=0.005, poll_interval=0.5, initial_wait=2,timeout_threshold=7)
    print("Starting Calibration phase")
    ser.write(b"angle 360\n")
    # turn 1 more as buffer
    ser.write(b"run\n")

    all_masses = []
    bal.tare()
    ser.write(b"angle 360\n")   
    ser.flush()
    time.sleep(0.5)
    for _ in range(weigh_iters):
        
        bal_init = bal_stable_reading(bal)
        ser.write(b"run\n")
        time.sleep(2)
        bal_fin = bal_stable_reading(bal)
        all_masses.append(round(bal_fin-bal_init,3))

    print(all_masses)
    move_CNC(controller, well, -5, well_params)
    ser.close()


if __name__ == "__main__":
    main()


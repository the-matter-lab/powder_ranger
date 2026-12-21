# Powder Ranger

<p align="center">
  <img src="docs/Powder_Ranger_continuous_flow.png" alt="Cartoon of a character in a green suit holding a screw dosing head that pours powder into a vial on a balance labelled POWDER RANGER" width="600">
</p>

Gravimetric powder dosing into well plates. A CNC gantry carries an
Arduino-driven dosing head over the plate, and a Sartorius balance under the
plate measures what each well receives, so the head keeps dispensing until
each well reaches its target mass.

The repository contains:

- `examples/doser_calibration.py`: measures how much powder the dosing head
  dispenses per revolution (g/rev).
- `examples/wellplate_dosing.py`: doses a list of wells to target masses.
- `powder_ranger`: a small Python package with the CNC controller, serial
  port detection and well plate geometry that both scripts use.
- `arduino_firmware/dosing_head.hex`: firmware for the dosing head's Arduino.
- `models/`: 3D models of the dosing head parts and the weighing station.
- `manuscript_data/`: data and plotting scripts for the manuscript figures.

## Hardware

| Device | Connection | Notes |
|---|---|---|
| CNC gantry | USB serial (Grbl, 115200 baud) | Configured for the Genmitsu 4040 PRO; settings for a Genmitsu 3018-PROVer V2 are also included |
| Dosing head | USB serial to an Arduino Uno (9600 baud) | Firmware in `arduino_firmware/`; see [Flashing the dosing head firmware](#flashing-the-dosing-head-firmware) |
| Sartorius balance | RS-232 through a USB adapter | Driven with [`matterlab_balances`](https://gitlab.com/aspuru-guzik-group/self-driving-lab/devices/balances) |
| Computer | | Developed on a Raspberry Pi 5; any Linux machine with the three USB serial ports should work |

The well plate (or a single container, for calibration) sits on the balance,
under the dosing head.

## Installation

Requires Python 3.10 to 3.13. The pinned `matplotlib==3.10.0` has no prebuilt
package for Python 3.14 or later, so pip would try to compile it from source.
Raspberry Pi OS Bookworm (Python 3.11) and Trixie (Python 3.13) both work.

```bash
git clone https://github.com/the-matter-lab/powder_ranger.git
cd powder_ranger
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

This installs `pyserial`, `PyYAML`, `matplotlib`, `matterlab_balances` and
`matterlab_serial_device`.

If you get a permission error opening a serial port, add your user to the
`dialout` group (`sudo usermod -aG dialout $USER`), then log out and back in.

## Flashing the dosing head firmware

`arduino_firmware/dosing_head.hex` is built for the ATmega328P on an Arduino
Uno. It is a full copy of a programmed chip, including the Uno's bootloader;
the source code of the sketch is not in this repository. To flash it over USB
with `avrdude` (`sudo apt install avrdude`):

```bash
avrdude -p atmega328p -c arduino -P /dev/ttyACM0 -b 115200 -U flash:w:arduino_firmware/dosing_head.hex:i
```

Replace `/dev/ttyACM0` with the Arduino's port (`ls /dev/ttyACM* /dev/ttyUSB*`).
This command has not been tested with this file yet.

## Setup

### 1. Serial ports

Plug in the CNC, the Arduino and the balance, then run:

```bash
python -m powder_ranger.ports --output examples/ports.yaml
```

This finds each device by its USB vendor ID and writes its
`/dev/serial/by-id/` path to `examples/ports.yaml`. Detection only reads the
device list that Linux provides; it doesn't open any port or send anything.
Run it again whenever the USB wiring changes.

```yaml
cnc: /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
balance: /dev/serial/by-id/usb-Prolific_Technology_Inc._USB-Serial_Controller_...-if00-port0
arduino: /dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_...-if00
```

A device that can't be identified is written as `null`. Fill it in by hand;
`python -m powder_ranger.ports --list` shows every serial device with its
USB IDs. An Arduino clone with a CH340 USB chip has the same vendor ID as the
CNC, so the two can't be told apart automatically and both are left `null`.

`ports.yaml` is specific to each machine and is ignored by git. Both scripts
also accept `--cnc-port`, `--balance-port` and `--arduino-port`, which take
precedence over the file.

### 2. CNC travel limits

`src/powder_ranger/cnc_settings.yaml` holds the travel limits for each CNC
model. The scripts refuse to move to an X/Y position outside them, and clamp Z
to them. Select a model with `--model` (default: `Genmitsu 4040 PRO`). The
model names contain spaces, so quote them:

```bash
python examples/wellplate_dosing.py --model "Genmitsu 3018-PROVer V2"
```

For the 4040 PRO, Y is negative (−400 to 0) because the gantry homes at the far
side (Grbl `$23=1`, from `homing_dir_invert`). The scripts send `$23` to the
CNC only when homing with `--home-before`; otherwise the CNC uses the value
already stored in it.

### 3. Plate geometry

`examples/well_params.yaml` describes where the plate is, in CNC coordinates:

| Key | Meaning |
|---|---|
| `well_dx`, `well_dy` | Well spacing (mm), measured on the plate |
| `A1_CNC_x`, `A1_CNC_y` | CNC coordinates (mm) of well A1, read off the CNC with the head centred over A1 |
| `pre_dose_height` | CNC Z (mm) for moving between wells and for taring |
| `dosing_height` | CNC Z (mm) while dispensing; must be at or below `pre_dose_height` (Z is negative downward) |

The plate is mounted at right angles to the CNC axes: moving from A1 to A2
decreases CNC X by `well_dx`, and moving from A1 to B1 increases CNC Y by
`well_dy`.

The file also contains a commented-out block for calibrating in a single
container in the middle of the plate. To use it, comment out the plate values
and uncomment that block. With both spacings set to 0, every well name points
at the container.

### 4. Dosing plan

`examples/doses.csv` lists the wells to dose:

```csv
Well,Mass,mass_per_rev
A1,0.1,0.033
A2,0.1,
A3,0.1,
```

- `Well`: well name, for example `A1` or `B12`.
- `Mass`: target mass in grams.
- `mass_per_rev`: grams dispensed per revolution of the dosing head, from
  calibration. Fill it in on the first row only.

The header must be exactly `Well,Mass,mass_per_rev`, and each well may appear
only once.

## Calibrating the dosing head

```bash
python examples/doser_calibration.py
```

The script:

1. Asks which well to calibrate in. It asks again if the answer isn't a valid
   well name or the well is outside the CNC limits.
2. Connects to the balance, the CNC and the Arduino, and checks that the
   Arduino responds.
3. Raises the head to `pre_dose_height` if it is below it, before any X/Y move.
4. Asks you to confirm the plate (or container) is on the balance.
5. Moves over the well, tares, and lowers to `dosing_height`.
6. Turns the head one revolution at a time until the balance reads at least
   0.01 g, then turns one more revolution.
7. Turns one revolution at a time 10 times, weighing before and after each.
8. Prints the 10 masses (g per revolution) and raises the head to Z = −5.

Use the average of the printed masses as `mass_per_rev` in `doses.csv`.

## Dosing a plate

```bash
python examples/wellplate_dosing.py
```

Before anything is opened or moved, the script checks `well_params.yaml`,
`doses.csv` and the serial ports, and that every well in the plan is within
the CNC limits. It then:

1. Connects to the balance, the CNC and the Arduino, and checks that the
   Arduino responds.
2. Raises the head to `pre_dose_height` if it is below it, before any X/Y move.
3. Asks you to confirm the plate is on the balance, then tares.
4. For each well in `doses.csv`:
   - moves over the well at `pre_dose_height` and tares;
   - lowers to `dosing_height` and dispenses in steps until the well holds at
     least its target mass minus 0.005 g. Each step turns 80% of the angle
     needed for the remaining mass (calculated from `mass_per_rev`), and at
     least 5°. Overshoot is not corrected, so a well can end up above its
     target;
   - rises to `pre_dose_height` and records the balance reading.
5. Raises the head to Z = −5 and prints the mass recorded for each well.

A recorded mass of −100 means the balance reading didn't settle in time.

## Command-line options

Both scripts accept:

| Option | Default | Meaning |
|---|---|---|
| `--model` | `Genmitsu 4040 PRO` | CNC model in `cnc_settings.yaml` |
| `--ports-file` | `examples/ports.yaml` | Serial port mapping |
| `--cnc-port`, `--balance-port`, `--arduino-port` | from the ports file | Override one port |
| `--well-params` | `examples/well_params.yaml` | Plate geometry |
| `--home-before` | off | Home the CNC after setup and before the first move |

`wellplate_dosing.py` also accepts `--doses` (default: `examples/doses.csv`).

## Safety

- Homing is off unless you pass `--home-before`.
- The head is raised straight up to `pre_dose_height` before the first X/Y
  move, and is never lowered at that step.
- X/Y targets outside the CNC limits stop the script; Z is clamped to the
  limits.
- A missing or invalid plate file, dosing plan or serial port stops the
  script before any device is opened.
- If the Arduino doesn't confirm its settings, the script stops before the
  CNC moves.

## Dosing head serial commands

The scripts send newline-terminated text commands at 9600 baud:

| Command | Expected reply | Effect |
|---|---|---|
| `tpr 2` | `Setting TPR = 2` | Sets the time per revolution, in seconds |
| `angle <degrees>` | `Setting angle = <degrees>` | Sets how far the next `run` turns the head |
| `run` | | Turns the head by the set angle |

The scripts check only the reply to `tpr 2`. The firmware also accepts
`rev angle`, `vib on` and `vib off`, which the scripts don't use.

Opening the serial port resets the Arduino, which prints `Start!` when ready.
The scripts wait up to 8 seconds for it before sending commands.

## Project layout

```
arduino_firmware/
  dosing_head.hex         dosing head firmware (Arduino Uno)
examples/
  doser_calibration.py    calibrate mass per revolution
  wellplate_dosing.py     dose the wells in doses.csv
  well_params.yaml        plate geometry
  doses.csv               dosing plan
  ports.yaml              serial ports (generated, not in git)
manuscript_data/          data and plotting scripts for the manuscript figures
models/                   3D models (STL, 3MF, STEP)
src/powder_ranger/
  cnc_controller.py       Grbl G-code over serial, CNC settings loader
  cnc_settings.yaml       CNC travel limits per model
  ports.py                serial port detection (python -m powder_ranger.ports)
  wellplate.py            plate geometry file and well coordinates
```

## License

MIT. See [LICENSE](LICENSE).

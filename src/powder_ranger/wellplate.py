"""
Well plate definition: loading the plate geometry file and converting well
names (A1, B12, ...) to CNC coordinates.

The geometry file is YAML with exactly these keys (see examples/well_params.yaml):

    well_dx, well_dy      well spacing (mm), measured on the plate itself
    A1_CNC_x, A1_CNC_y    CNC coordinates (mm) of well A1
    pre_dose_height       CNC Z (mm) for travelling between wells / taring
    dosing_height         CNC Z (mm) while dispensing; must be <= pre_dose_height

The plate module is mounted orthogonal to the CNC, so a number step (A1 -> A2)
moves CNC X by -well_dx, and a letter step (A1 -> B1) moves CNC Y by +well_dy.
"""

import re

import yaml

WELL_PARAM_KEYS = ("well_dx", "well_dy", "A1_CNC_x", "A1_CNC_y", "pre_dose_height", "dosing_height")

_WELL_NAME = re.compile(r"([A-Z])([0-9]+)")


def parse_well(name):
    """Return (row_index, col_index), both 0-based, for a well name like 'B12'.

    Case-insensitive; raises ValueError for anything else.
    """
    m = _WELL_NAME.fullmatch(str(name).strip().upper())
    if not m or int(m.group(2)) < 1:
        raise ValueError(f"bad well name {name!r} (expected e.g. A1, B12)")
    return ord(m.group(1)) - ord("A"), int(m.group(2)) - 1


def well_to_coords(well, well_params):
    """Return the CNC (X, Y) of a well, given the plate geometry."""
    row, col = parse_well(well)
    x = well_params["A1_CNC_x"] - col * well_params["well_dx"]  # A1 -> A2: X decreases
    y = well_params["A1_CNC_y"] + row * well_params["well_dy"]  # A1 -> B1: Y increases
    return x, y


def load_well_params(path):
    """Load plate geometry from a YAML file, rejecting missing, misspelled or non-numeric keys."""
    try:
        with open(path) as f:
            params = yaml.safe_load(f)
    except OSError as e:
        raise SystemExit(f"Could not read well params file {path}: {e}")
    except yaml.YAMLError as e:
        raise SystemExit(f"Well params file {path} is not valid YAML: {e}")

    if not isinstance(params, dict):
        raise SystemExit(f"Well params file {path} must contain key: value pairs.")
    missing = [k for k in WELL_PARAM_KEYS if k not in params]
    unknown = [k for k in params if k not in WELL_PARAM_KEYS]
    if missing or unknown:
        raise SystemExit(
            f"Well params file {path}: missing {missing or 'none'}, unknown {unknown or 'none'}. "
            f"Expected exactly: {', '.join(WELL_PARAM_KEYS)} (case-sensitive)."
        )
    bad = [k for k in WELL_PARAM_KEYS
           if isinstance(params[k], bool) or not isinstance(params[k], (int, float))]
    if bad:
        raise SystemExit(f"Well params file {path}: values must be numbers: {bad}")
    # Z is negative going down: the head travels between wells at pre_dose_height,
    # so it must not be lower than dosing_height.
    if params["dosing_height"] > params["pre_dose_height"]:
        raise SystemExit(
            f"Well params file {path}: dosing_height ({params['dosing_height']}) is above "
            f"pre_dose_height ({params['pre_dose_height']}). Z is negative downward, so "
            f"dosing_height should be the more negative value."
        )
    return {k: params[k] for k in WELL_PARAM_KEYS}

"""
powder_ranger - powder dosing into well plates with a CNC gantry,
an Arduino-driven dosing head and a Sartorius balance.

Modules:
- cnc_controller: CNC_Controller (Grbl G-code over serial), load_config, CNC_Simulator
- ports: detect and load the serial port mapping (python -m powder_ranger.ports)
- wellplate: load the plate geometry file and convert well names to CNC coordinates
"""

# Suppress verbose matplotlib font_manager logs (e.g. on Raspberry Pi)
import logging
logging.getLogger('matplotlib.font_manager').setLevel(logging.WARNING)

from .cnc_controller import load_config, find_port, CNC_Controller, CNC_Simulator

__all__ = ['load_config', 'find_port', 'CNC_Controller', 'CNC_Simulator']

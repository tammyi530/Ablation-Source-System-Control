# Notes for AI assistants

Owner: Xiaoyu (master's student, Laborastrophysik, Uni Kassel). She does not code; explain in simple Chinese, keep answers short.

## Hardware
- Raspberry Pi 3B+ "ValvePi" (user `valvepi`), inside Fabian's "RasPi Motor HATs" box: 8 stacked Adafruit DC & Stepper Motor HATs at I2C 0x60–0x67.
- This project: HAT 4 (0x64). M1 = rotation motor, M2 = translation motor (lead screw). Both 12 V DC motors, 2 wires each, via front connector 4/5.
- Limit switches Omron SS-5GLT, wired COM + NC (changed from NO: false triggers from noise on the long cable), to GPIO 16 (left; moved from GPIO 17 because of an intermittent contact in the pin-11 path, top HAT header was partly melted) and GPIO 27 (right), other side GND. Internal pull-ups.
- Do NOT use GPIO 5 (Fabian's nozzle limit switch) or GPIO 2/3 (I2C). Fabian's `stepper-mit-endschalter.service` (carma-acquisition repo) runs on the same Pi and uses other HATs — never touch it.
- Python on the Pi: `/home/valvepi/stepper/venv/bin/python3` (has adafruit-circuitpython-motorkit and gpiozero).

## Code
- `ablation/controller.py`: scan logic + safety stops (pure logic, tested with `SimRig`).
- `ablation/hardware.py`: `PiRig` (real) and `SimRig` (simulation).
- `ablation/gui.py`: tkinter window. `run.py` starts it (`--sim` for simulation).
- `tools/hw_test.py`: step-by-step hardware check.
- Settings only in `config.toml`.
- Workflow: edit here → push to GitHub → `git pull` on the Pi → test.
- Run `python3 -m pytest tests` before pushing.

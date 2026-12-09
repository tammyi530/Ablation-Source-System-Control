# Ablation Source Control

Control software for the laser ablation source (Raspberry Pi 3B+ "ValvePi" + Adafruit MotorHAT).

- **Rotation motor** (HAT 4, M1) turns the sample rod.
- **Translation motor** (HAT 4, M2) drives the lead screw and moves the rod left/right.
- **Limit switches** (Omron SS-5GLT, COM + NO): left switch → move right, right switch → move left.

All settings (HAT, channels, GPIO pins, speeds, directions) are in `config.toml`.

## Wiring

| Part | Connection |
|---|---|
| Motors | Front panel connector **4/5**, top 4 pins → HAT 4 M1 (rotation) + M2 (translation) |
| Motor power | **12 V**, jack below connector 4/5 (center +) |
| Left switch | COM → GPIO 17 (pin 11), NO → GND (pin 9) |
| Right switch | COM → GPIO 27 (pin 13), NO → GND (pin 14) |

## Install on the Pi (once)

```
cd ~
git clone https://github.com/tammyi530/Ablation-Source-System-Control.git
```

## Update and run

```
cd ~/Ablation-Source-System-Control
git pull
/home/valvepi/stepper/venv/bin/python3 tools/hw_test.py   # first: hardware check
/home/valvepi/stepper/venv/bin/python3 run.py             # the control window
```

`python3 run.py --sim` runs the window without hardware (simulation).

## Safety stops

The program stops both motors and shows an error when:
- both switches are hit at once (wiring fault),
- the rod hits the switch behind it (direction wrong → flip `translation_sign`),
- a switch stays hit after reversing,
- no switch is reached within `max_stroke_s`.

Press **STOP** or **Esc** at any time. Closing the window also stops the motors.

## Tests

```
python3 -m pytest tests
```

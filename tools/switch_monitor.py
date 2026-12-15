"""Show the RAW limit switch signals, to find noise or bad contacts.

Run on the Pi:
    python3 tools/switch_monitor.py              # motors off
    python3 tools/switch_monitor.py --rotation   # rotation motor on (50 %) to test noise

Every 0.5 s it prints, for each switch, how many of the ~100 raw reads said "hit".
Press the switches by hand and watch:
  * pressed -> 100 %, released -> 0 %         : switch and wiring are fine
  * pressed -> somewhere between, e.g. 30 %    : noise (worse with --rotation)
                                                 -> add a 1 kOhm pull-up resistor
  * pressed -> sometimes 100 %, sometimes 0 %  : bad contact (solder joint,
                                                 terminal block, header, switch)
Stop with Ctrl+C (motors are switched off).
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ablation import config  # noqa: E402
from ablation.hardware import PiRig  # noqa: E402


def bar(frac, width=20):
    n = round(frac * width)
    return "#" * n + "." * (width - n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rotation", action="store_true", help="run the rotation motor at 50 %%")
    args = ap.parse_args()

    cfg = config.load()
    rig = PiRig(cfg)
    try:
        if args.rotation:
            rig.set_rotation(0.5 * cfg.rotation_sign)
            print("Rotation motor ON (50 %)")
        print(f"Switch type {cfg.switch_type}: left GPIO {cfg.left_gpio}, right GPIO {cfg.right_gpio}")
        print("Press the switches by hand. Ctrl+C to stop.\n")
        while True:
            n = hl = hr = 0
            t_end = time.monotonic() + 0.5
            while time.monotonic() < t_end:
                left, right = rig.read_switches()
                hl += left
                hr += right
                n += 1
                time.sleep(0.005)
            fl, fr = hl / n, hr / n
            print(f"left {fl:4.0%} {bar(fl)}    right {fr:4.0%} {bar(fr)}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        rig.close()
        print("\nMotors off.")


if __name__ == "__main__":
    main()

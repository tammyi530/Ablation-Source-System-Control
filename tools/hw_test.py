"""Quick hardware check, step by step. Run on the Pi:

    python3 tools/hw_test.py

1. Shows the two limit switches live (press them by hand).
2. Turns the rotation motor for 2 s.
3. Moves the translation motor for 1 s "right", then 1 s "left".
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ablation import config  # noqa: E402
from ablation.hardware import PiRig  # noqa: E402


def main():
    cfg = config.load()
    rig = PiRig(cfg)
    try:
        print(f"HAT {cfg.hat} (0x{0x60 + cfg.hat:02x}), rotation = M{cfg.rotation_channel}, "
              f"translation = M{cfg.translation_channel}")
        print(f"Switches: left GPIO {cfg.left_gpio}, right GPIO {cfg.right_gpio}, type {cfg.switch_type}")

        input("\n[1] Switch test: press Enter, then press the switches by hand for 15 s ...")
        end = time.monotonic() + 15
        last = None
        while time.monotonic() < end:
            s = rig.read_switches()
            if s != last:
                print(f"  left: {'HIT' if s[0] else 'free'}   right: {'HIT' if s[1] else 'free'}")
                last = s
            time.sleep(0.05)

        input("\n[2] Rotation motor 2 s at 50 %. Press Enter ...")
        rig.set_rotation(0.5 * cfg.rotation_sign)
        time.sleep(2)
        rig.set_rotation(0)

        input("\n[3] Translation motor: 1 s 'right', then 1 s 'left' at 50 %. Press Enter ...")
        for name, d in (("right", 1), ("left", -1)):
            print(f"  moving '{name}' ...")
            t_end = time.monotonic() + 1
            rig.set_translation(0.5 * d * cfg.translation_sign)
            while time.monotonic() < t_end:
                left, right = rig.read_switches()
                if (d > 0 and right) or (d < 0 and left):
                    print("  switch hit, stopped")
                    break
                time.sleep(0.02)
            rig.set_translation(0)
            time.sleep(0.5)
        print("\nDid 'right' really move the rod to the right? "
              "If not, set translation_sign = -1 in config.toml.")
    finally:
        rig.close()
        print("Motors off.")


if __name__ == "__main__":
    main()

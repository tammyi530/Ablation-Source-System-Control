"""Start the ablation source control.

On the Raspberry Pi:   python3 run.py
Without hardware:      python3 run.py --sim
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ablation import config  # noqa: E402
from ablation.controller import Controller  # noqa: E402
from ablation.hardware import PiRig, SimRig  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Ablation source control")
    ap.add_argument("--sim", action="store_true", help="simulate the hardware")
    ap.add_argument("--config", default=str(config.DEFAULT_PATH), help="path to config.toml")
    args = ap.parse_args()

    cfg = config.load(args.config)
    rig = SimRig() if args.sim else PiRig(cfg)
    ctrl = Controller(rig, cfg)
    ctrl.start_thread()

    from ablation import gui
    title = "Ablation Source Control" + ("  [SIMULATION]" if args.sim else "")
    try:
        gui.run(ctrl, title)
    finally:
        ctrl.shutdown()


if __name__ == "__main__":
    main()

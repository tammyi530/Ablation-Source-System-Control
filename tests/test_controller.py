import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ablation import config  # noqa: E402
from ablation.config import Config  # noqa: E402
from ablation.controller import Controller  # noqa: E402
from ablation.hardware import SimRig  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def make(start=5.0, true_sign=1, **cfg_kw):
    clock = FakeClock()
    cfg = Config(**{"max_stroke_s": 60, "release_timeout_s": 3, "debounce_samples": 3, **cfg_kw})
    rig = SimRig(length=10, speed=1.0, start=start, true_sign=true_sign, clock=clock)
    ctrl = Controller(rig, cfg, clock=clock)
    return ctrl, rig, clock


def run(ctrl, clock, seconds, dt=0.02):
    for _ in range(int(seconds / dt)):
        clock.t += dt
        ctrl.step()


def test_config_file_loads():
    cfg = config.load()
    assert cfg.hat == 4 and cfg.rotation_channel == 1 and cfg.translation_channel == 2


def test_scan_goes_back_and_forth():
    ctrl, rig, clock = make(translation_speed=100)
    run(ctrl, clock, 0.1)
    ctrl.start_scan()
    assert rig.rotation > 0
    xs = []
    for _ in range(4000):  # 80 s
        clock.t += 0.02
        ctrl.step()
        xs.append(rig.x)
    s = ctrl.status()
    assert s["mode"] == "scan", s["error"]
    assert s["strokes"] >= 6
    assert min(xs) < 0.1 and max(xs) > 9.9
    assert min(xs) >= -0.2 and max(xs) <= 10.2  # never runs far past a switch


def test_stop_turns_everything_off():
    ctrl, rig, clock = make()
    run(ctrl, clock, 0.1)
    ctrl.start_scan()
    run(ctrl, clock, 1)
    ctrl.stop()
    assert rig.rotation == 0 and rig.translation == 0
    assert ctrl.status()["mode"] == "idle"


def test_start_at_left_switch_moves_right():
    ctrl, rig, clock = make(start=0.0, start_direction="left", translation_speed=100)
    run(ctrl, clock, 0.1)
    assert ctrl.status()["left"]
    ctrl.start_scan()
    assert ctrl.status()["direction"] == "right"
    run(ctrl, clock, 2)
    assert rig.x > 1 and ctrl.status()["mode"] == "scan"


def test_wrong_translation_sign_is_detected():
    ctrl, rig, clock = make(true_sign=-1, translation_speed=100)
    run(ctrl, clock, 0.1)
    ctrl.start_scan()
    run(ctrl, clock, 30)
    s = ctrl.status()
    assert s["mode"] == "error"
    assert "translation_sign" in s["error"]
    assert rig.translation == 0 and rig.rotation == 0


def test_wrong_sign_detected_immediately_when_jogging():
    ctrl, rig, clock = make(start=0.5, true_sign=-1, translation_speed=100, jog_time_s=3)
    run(ctrl, clock, 0.1)
    ctrl.jog("right")  # actually moves left, into the left switch
    run(ctrl, clock, 2)
    s = ctrl.status()
    assert s["mode"] == "error" and "translation_sign" in s["error"]
    assert rig.x > -0.2


def test_broken_switch_times_out():
    ctrl, rig, clock = make(translation_speed=100, max_stroke_s=20)
    rig.broken_switch = "right"
    run(ctrl, clock, 0.1)
    ctrl.start_scan()
    run(ctrl, clock, 30)
    s = ctrl.status()
    assert s["mode"] == "error" and "No limit switch" in s["error"]
    assert rig.translation == 0


def test_both_switches_is_error():
    ctrl, rig, clock = make()
    rig.read_switches = lambda: (True, True)
    run(ctrl, clock, 0.2)
    assert ctrl.status()["mode"] == "error"
    assert not ctrl.start_scan()


def test_jog_stops_by_time_and_at_switch():
    ctrl, rig, clock = make(start=5.0, translation_speed=100, jog_time_s=1.0)
    run(ctrl, clock, 0.1)
    assert ctrl.jog("right")
    run(ctrl, clock, 1.5)
    assert ctrl.status()["mode"] == "idle" and rig.translation == 0
    assert 5.8 < rig.x < 6.2

    ctrl2, rig2, clock2 = make(start=9.5, translation_speed=100, jog_time_s=5.0)
    run(ctrl2, clock2, 0.1)
    ctrl2.jog("right")
    run(ctrl2, clock2, 3)
    assert ctrl2.status()["mode"] == "idle" and rig2.x < 10.2
    assert not ctrl2.jog("right")  # already at the right switch


def test_error_reset():
    ctrl, rig, clock = make(true_sign=-1, translation_speed=100)
    run(ctrl, clock, 0.1)
    ctrl.start_scan()
    run(ctrl, clock, 30)
    assert ctrl.status()["mode"] == "error"
    ctrl.reset_error()
    assert ctrl.status()["mode"] == "idle" and ctrl.status()["error"] == ""


def test_override_ignores_switches_and_stops_by_time():
    ctrl, rig, clock = make(start=9.0, translation_speed=100, override_max_s=4)
    run(ctrl, clock, 0.1)
    assert ctrl.start_override("right")
    run(ctrl, clock, 2)
    s = ctrl.status()
    assert s["mode"] == "override" and s["right"]  # switch hit, still moving
    assert rig.x > 10 and rig.translation != 0
    run(ctrl, clock, 3)
    assert ctrl.status()["mode"] == "idle" and rig.translation == 0


def test_override_stop_and_no_limit():
    ctrl, rig, clock = make(start=5.0, translation_speed=100, override_max_s=0)
    run(ctrl, clock, 0.1)
    ctrl.start_override("left")
    run(ctrl, clock, 30)
    assert ctrl.status()["mode"] == "override"
    ctrl.stop()
    assert ctrl.status()["mode"] == "idle" and rig.translation == 0


def test_override_not_allowed_while_scanning():
    ctrl, rig, clock = make()
    run(ctrl, clock, 0.1)
    ctrl.start_scan()
    assert not ctrl.start_override("left")
    assert ctrl.status()["mode"] == "scan"


def test_override_ignores_both_switches_fault():
    ctrl, rig, clock = make(override_max_s=5)
    run(ctrl, clock, 0.1)
    ctrl.start_override("right")
    rig.read_switches = lambda: (True, True)
    run(ctrl, clock, 1)
    assert ctrl.status()["mode"] == "override"


def test_start_direction_can_be_chosen():
    ctrl, rig, clock = make(start=5.0, start_direction="right", translation_speed=100)
    run(ctrl, clock, 0.1)
    assert ctrl.start_scan("left")
    assert ctrl.status()["direction"] == "left"
    run(ctrl, clock, 2)
    assert rig.x < 4


def test_start_direction_on_switch_moves_away():
    ctrl, rig, clock = make(start=0.0, translation_speed=100)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("left")  # already at the left switch -> must go right
    assert ctrl.status()["direction"] == "right"


class NoisyRig(SimRig):
    """While a switch is really hit, each read only shows 'hit' with probability p
    (what motor noise does to an NC switch with a weak pull-up)."""

    def __init__(self, p=0.4, seed=1, **kw):
        import random
        super().__init__(**kw)
        self.p = p
        self.rng = random.Random(seed)

    def read_switches(self):
        left, right = super().read_switches()
        return (left and self.rng.random() < self.p,
                right and self.rng.random() < self.p)


def test_scan_reverses_with_flickering_switches():
    clock = FakeClock()
    cfg = Config(translation_speed=100, max_stroke_s=60, debounce_samples=5, hit_samples=2)
    rig = NoisyRig(p=0.4, length=10, speed=1.0, start=5.0, clock=clock)
    ctrl = Controller(rig, cfg, clock=clock)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("right")
    xs = []
    for _ in range(4000):
        clock.t += 0.02
        ctrl.step()
        xs.append(rig.x)
    s = ctrl.status()
    assert s["mode"] == "scan", s["error"]
    assert s["strokes"] >= 6
    assert -0.5 < min(xs) and max(xs) < 10.5  # reverses before the mechanical end


def test_free_switch_needs_full_window_to_release():
    ctrl, rig, clock = make(debounce_samples=5, hit_samples=2)
    seq = [(True, False), (False, False), (True, False)] + [(False, False)] * 5
    it = iter(seq)
    rig.read_switches = lambda: next(it)
    states = []
    for _ in seq:
        clock.t += 0.02
        ctrl.step()
        states.append(ctrl.status()["left"])
    assert states[4] is True          # 2 hits within the 5-read window -> hit
    assert states[-1] is False        # released after 5 free reads in a row


def test_scan_with_very_flickering_switches_no_false_wrong_way():
    for seed in (1, 2, 3):
        clock = FakeClock()
        cfg = Config(translation_speed=100, max_stroke_s=60, debounce_samples=5, hit_samples=2)
        rig = NoisyRig(p=0.2, seed=seed, length=10, speed=1.0, start=5.0, clock=clock)
        ctrl = Controller(rig, cfg, clock=clock)
        run(ctrl, clock, 0.1)
        ctrl.start_scan("right")
        run(ctrl, clock, 100)
        s = ctrl.status()
        assert s["mode"] == "scan", s["error"]
        assert s["strokes"] >= 8


def test_stuck_switch_after_good_strokes_gives_mechanics_message():
    ctrl, rig, clock = make(translation_speed=100, release_timeout_s=3)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("right")
    run(ctrl, clock, 40)                      # several good reversals
    assert ctrl.status()["strokes"] >= 3
    real = rig.read_switches
    rig.read_switches = lambda: (real()[0], True)   # right switch now stuck hit
    run(ctrl, clock, 30)
    s = ctrl.status()
    assert s["mode"] == "error" and "stuck" in s["error"]
    assert "worked before" in s["error"]


def _sticky_scan(kick_speed, seconds=80):
    clock = FakeClock()
    cfg = Config(translation_speed=50, max_stroke_s=60, release_timeout_s=5,
                 kick_speed=kick_speed, kick_time_s=0.5)
    rig = SimRig(length=10, speed=1.0, start=5.0, clock=clock, breakaway=0.8)
    ctrl = Controller(rig, cfg, clock=clock)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("right")
    run(ctrl, clock, seconds)
    return ctrl.status(), rig


def test_sticky_screw_fails_without_kick():
    s, rig = _sticky_scan(kick_speed=0)
    assert s["mode"] == "error"        # motor at 50 % never breaks away


def test_sticky_screw_scans_with_kick():
    s, rig = _sticky_scan(kick_speed=100)   # 80 s at 50 % = ~4 strokes of 20 s
    assert s["mode"] == "scan", s["error"]
    assert s["strokes"] >= 3


def test_kick_lasts_kick_time_then_normal_speed():
    ctrl, rig, clock = make(translation_speed=40, kick_speed=100, kick_time_s=0.5)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("right")
    assert rig.translation == 1.0
    run(ctrl, clock, 0.3)
    assert rig.translation == 1.0
    run(ctrl, clock, 0.4)
    assert abs(rig.translation - 0.4) < 1e-9


def test_reversal_brakes_then_kicks_then_normal_speed():
    ctrl, rig, clock = make(start=9.0, translation_speed=50, kick_speed=100,
                            kick_time_s=0.5, reverse_pause_s=0.2)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("right")
    trace = []
    for _ in range(400):
        clock.t += 0.01
        ctrl.step()
        trace.append(rig.translation)
    i = next(k for k, v in enumerate(trace) if v <= 0)   # first non-forward output
    assert trace[i] == 0.0                                # brake first
    brake = [v for v in trace[i:] if v == 0.0]
    assert 0.15 <= len(brake) * 0.01 <= 0.3               # ~0.2 s pause
    after = [v for v in trace[i:] if v != 0.0]
    assert after[0] == -1.0                               # then full kick backwards
    assert after[-1] == -0.5                              # then normal speed
    assert ctrl.status()["mode"] == "scan"


def test_jam_after_brief_release_is_caught_fast():
    """Rod reverses at the left switch, the switch lets go for a moment, then the rod
    stays jammed on it. Must stop after ~release_timeout, not after max_stroke_s."""
    ctrl, rig, clock = make(start=0.5, translation_speed=100, release_timeout_s=5,
                            max_stroke_s=120)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("left")
    run(ctrl, clock, 1.0)                     # reaches left switch, reverses
    assert ctrl.status()["direction"] == "right"
    seq = iter([(False, False)] * 10)          # brief release (0.2 s)
    rig.read_switches = lambda: next(seq, (True, False))   # then jammed on the left switch
    t0 = clock.t
    run(ctrl, clock, 20)
    s = ctrl.status()
    assert s["mode"] == "error" and "jammed" in s["error"]
    # stopped within ~release_timeout (5 s) of the re-hit, not 120 s
    assert ctrl.status()["mode"] == "error"


def test_short_flicker_of_switch_behind_is_ignored():
    ctrl, rig, clock = make(start=5.0, translation_speed=100, release_timeout_s=5)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("left")
    run(ctrl, clock, 6)                       # reverse at left, moving right
    assert ctrl.status()["direction"] == "right"
    real = rig.read_switches
    n = {"i": 0}
    def flicker():
        n["i"] += 1
        l, r = real()
        return (l or n["i"] % 50 < 3, r)      # left flickers briefly every second
    rig.read_switches = flicker
    run(ctrl, clock, 20)
    assert ctrl.status()["mode"] == "scan", ctrl.status()["error"]


def test_reversal_counter_restarts_with_each_scan():
    ctrl, rig, clock = make(translation_speed=100)
    run(ctrl, clock, 0.1)
    ctrl.start_scan("right")
    run(ctrl, clock, 40)
    first = ctrl.status()["scan_reversals"]
    assert first >= 3
    ctrl.stop()
    ctrl.start_scan("right")
    assert ctrl.status()["scan_reversals"] == 0
    assert ctrl.status()["strokes"] == first

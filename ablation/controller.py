"""Scan logic: rotate the rod and move it back and forth between the limit switches.

Left switch hit  -> translation moves right.
Right switch hit -> translation moves left.

Safety stops (mode becomes "error", all motors stop):
  * both switches hit at the same time (wiring fault)
  * no switch reached within max_stroke_s (switch broken / not connected)
  * after reversing, the switch does not release within release_timeout_s
    (the translation direction is wrong -> flip translation_sign in config.toml)
"""

import threading
import time


class Controller:
    def __init__(self, rig, cfg, clock=time.monotonic):
        self.rig = rig
        self.cfg = cfg
        self.clock = clock
        self._lock = threading.Lock()

        self.mode = "idle"            # idle / scan / jog / override / error
        self.rotation_on = False
        self.direction = None         # "left" / "right" / None
        self.error = ""
        self.strokes = 0
        self.rotation_speed = cfg.rotation_speed
        self.translation_speed = cfg.translation_speed

        self.left = False             # debounced switch states
        self.right = False
        self._hist = []
        self._stroke_start = 0.0
        self._reversed_from = None    # switch we just reversed away from
        self._released = True
        self._scan_reversals = 0
        self._reverse_time = 0.0
        self._jog_end = 0.0
        self._override_end = None
        self._kick_until = 0.0
        self._pause_until = 0.0
        self._behind_hit_since = None
        self._last_dir = None

        self._thread = None
        self._running = False

    # ---------- commands (safe to call from the GUI) ----------

    def start_scan(self, direction=None):
        """Start scanning. direction = "left"/"right" for the first stroke
        (None = start_direction from config.toml). If the rod already sits on a
        switch, it always starts away from that switch."""
        if direction not in (None, "left", "right"):
            return False
        with self._lock:
            if self.mode == "error":
                return False
            now = self.clock()
            if self.left and self.right:
                self._fail("Both limit switches are hit. Check the wiring.")
                return False
            if self.left:
                self.direction = "right"
                self._mark_reverse("left", now)
            elif self.right:
                self.direction = "left"
                self._mark_reverse("right", now)
            else:
                self.direction = direction or self.cfg.start_direction
                self._reversed_from = None
            self._stroke_start = now
            self._scan_reversals = 0
            self.mode = "scan"
            self.rotation_on = True
            self._apply()
            return True

    def stop(self):
        with self._lock:
            if self.mode != "error":
                self.mode = "idle"
            self.rotation_on = False
            self.direction = None
            self._apply()

    def jog(self, direction):
        """Move the rod a short time (jog_time_s) in one direction. Only when idle."""
        with self._lock:
            if self.mode not in ("idle", "jog"):
                return False
            if (direction == "left" and self.left) or (direction == "right" and self.right):
                return False  # already at that switch
            self.mode = "jog"
            self.direction = direction
            # a switch that is hit now is behind us: it must release, not count as wrong way
            self._reversed_from = "left" if self.left else "right" if self.right else None
            self._jog_end = self.clock() + self.cfg.jog_time_s
            self._apply()
            return True

    def start_override(self, direction):
        """Move left/right IGNORING the limit switches, until STOP (or override_max_s).

        Only from idle/jog/override. The operator is responsible for the end of travel.
        """
        if direction not in ("left", "right"):
            return False
        with self._lock:
            if self.mode not in ("idle", "jog", "override"):
                return False
            self.mode = "override"
            self.direction = direction
            limit = self.cfg.override_max_s
            self._override_end = self.clock() + limit if limit > 0 else None
            self._apply()
            return True

    def set_rotation_on(self, on):
        with self._lock:
            if self.mode == "error":
                return
            self.rotation_on = bool(on)
            self._apply()

    def set_speeds(self, rotation=None, translation=None):
        with self._lock:
            if rotation is not None:
                self.rotation_speed = max(0.0, min(100.0, float(rotation)))
            if translation is not None:
                self.translation_speed = max(0.0, min(100.0, float(translation)))
            self._apply()

    def reset_error(self):
        with self._lock:
            if self.mode == "error":
                self.mode = "idle"
                self.error = ""
                self.direction = None
                self.rotation_on = False
                self._apply()

    def status(self):
        with self._lock:
            return {
                "mode": self.mode,
                "direction": self.direction,
                "rotation_on": self.rotation_on,
                "left": self.left,
                "right": self.right,
                "strokes": self.strokes,
                "scan_reversals": self._scan_reversals,
                "error": self.error,
                "rotation_speed": self.rotation_speed,
                "translation_speed": self.translation_speed,
            }

    # ---------- background loop ----------

    def start_thread(self):
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def shutdown(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        with self._lock:
            self.mode = "idle"
            self.rotation_on = False
            self.direction = None
            self._apply()
        self.rig.close()

    def _loop(self):
        while self._running:
            try:
                self.step()
            except Exception as exc:  # never leave motors running on a crash
                with self._lock:
                    self._fail(f"Internal error: {exc}")
            time.sleep(self.cfg.poll_interval_s)

    def step(self):
        """One control cycle: read switches, decide, set motors."""
        raw = self.rig.read_switches()
        with self._lock:
            now = self.clock()
            self._debounce(raw)

            if self._pause_until and now >= self._pause_until:
                self._pause_until = 0.0
                self._apply()  # pause over: start the new direction (with kick)

            if self._kick_until and now >= self._kick_until:
                self._kick_until = 0.0
                self._apply()  # kick over: back to the normal speed

            if self.mode == "error":
                return

            if self.mode == "override":
                # switches are ignored on purpose; only the time limit applies
                if self._override_end is not None and now >= self._override_end:
                    self.mode = "idle"
                    self.direction = None
                    self._apply()
                return

            if self.left and self.right:
                self._fail("Both limit switches are hit. Check the wiring.")
                return

            if self.mode == "scan":
                self._scan_step(now)
            elif self.mode == "jog":
                side = self._wrong_way()
                if side:
                    self._fail_wrong_way(side)
                elif (self.direction == "left" and self.left) or (
                    self.direction == "right" and self.right
                ):
                    self.mode = "idle"
                    self.direction = None
                    self._apply()
                elif now >= self._jog_end:
                    self.mode = "idle"
                    self.direction = None
                    self._apply()

    def _wrong_way(self):
        """True if the rod hit the switch BEHIND it (moving away from it should not hit it)."""
        if self.direction == "right" and self.left and self._reversed_from != "left":
            return "left"
        if self.direction == "left" and self.right and self._reversed_from != "right":
            return "right"
        return None

    def _fail_wrong_way(self, side):
        self._fail(
            f"Moving {self.direction} but the {side} switch was hit. "
            "The translation direction is the wrong way round: "
            "set translation_sign to the other value (1 / -1) in config.toml."
        )

    def _scan_step(self, now):
        side = self._wrong_way()
        if side:
            self._fail_wrong_way(side)
            return
        if self.direction == "left" and self.left:
            self.direction = "right"
            self.strokes += 1
            self._scan_reversals += 1
            self._mark_reverse("left", now, pause=True)
            self._apply()
        elif self.direction == "right" and self.right:
            self.direction = "left"
            self.strokes += 1
            self._scan_reversals += 1
            self._mark_reverse("right", now, pause=True)
            self._apply()

        if self._reversed_from and not self._released:
            still_hit = self.left if self._reversed_from == "left" else self.right
            if not still_hit:
                self._released = True  # keep _reversed_from for the rest of this stroke
            elif now - self._reverse_time > self.cfg.release_timeout_s:
                side = self._reversed_from
                if self._scan_reversals >= 2:
                    # direction already proven by earlier reversals in this scan
                    self._fail(
                        f"The {side} switch stays hit {self.cfg.release_timeout_s:g} s after "
                        "reversing, although the direction worked before. The rod is probably "
                        f"stuck at the {side} end (pushed too far past the switch), or the "
                        f"{side} switch lever is stuck. Check the mechanics; a lower translation "
                        "speed or moving the switch a bit inwards helps."
                    )
                else:
                    self._fail(
                        f"The {side} switch stays hit after reversing. The rod is stuck, or the "
                        "translation direction is the wrong way round (then set translation_sign "
                        "to the other value, 1 / -1, in config.toml)."
                    )
                return

        # switch BEHIND the rod hit again after it had released: the rod did not get away
        # (jammed at that end). Short flickers are fine, a sustained hit is not.
        if self._reversed_from and self._released:
            behind_hit = self.left if self._reversed_from == "left" else self.right
            if not behind_hit:
                self._behind_hit_since = None
            elif self._behind_hit_since is None:
                self._behind_hit_since = now
            elif now - self._behind_hit_since > self.cfg.release_timeout_s:
                side = self._reversed_from
                self._fail(
                    f"The {side} switch is hit again and stays hit, although the rod should be "
                    f"moving away from it. The rod is probably jammed at the {side} end. "
                    "Lower the translation speed (e.g. 60-70 %) or move the switch a bit "
                    "inwards so the rod has room to stop."
                )
                return

        if now - self._stroke_start > self.cfg.max_stroke_s:
            self._fail(
                f"No limit switch reached within {self.cfg.max_stroke_s:.0f} s. "
                "Check the switch wiring, or raise max_stroke_s if the stroke is just slow."
            )

    # ---------- helpers (call with lock held) ----------

    def _mark_reverse(self, side, now, pause=False):
        self._behind_hit_since = None
        if pause and self.cfg.reverse_pause_s > 0:
            self._pause_until = now + self.cfg.reverse_pause_s
        self._reversed_from = side      # the switch behind us for this whole stroke
        self._released = False
        self._reverse_time = now
        self._stroke_start = now

    def _debounce(self, raw):
        """Filter the switch readings over the last `debounce_samples` reads.

        Asymmetric on purpose: with NC wiring the "hit" state is the weak one
        (only the pull-up holds the line), so motor noise makes it flicker.
          * becomes HIT  when at least `hit_samples` of the window read hit
          * becomes FREE only when the whole window reads free
        """
        n = max(1, self.cfg.debounce_samples)
        k = max(1, min(self.cfg.hit_samples, n))
        self._hist.append(tuple(raw))
        if len(self._hist) > n:
            self._hist.pop(0)
        if len(self._hist) < n:
            return
        for i, name in ((0, "left"), (1, "right")):
            hits = sum(1 for h in self._hist if h[i])
            if not getattr(self, name) and hits >= k:
                setattr(self, name, True)
            elif getattr(self, name) and hits == 0:
                setattr(self, name, False)

    def _fail(self, msg):
        self._pause_until = 0.0
        self.mode = "error"
        self.error = msg
        self.rotation_on = False
        self.direction = None
        self._apply()
        print("ERROR:", msg, flush=True)

    def _apply(self):
        cfg = self.cfg
        now = self.clock()
        rot = cfg.rotation_sign * self.rotation_speed / 100 if self.rotation_on else 0.0
        # every start / reversal of the translation motor gets a short kick
        pausing = self.direction is not None and now < self._pause_until
        if self.direction != self._last_dir:
            if self.direction is not None and cfg.kick_time_s > 0 and cfg.kick_speed > 0:
                start = self._pause_until if pausing else now
                self._kick_until = start + cfg.kick_time_s
            self._last_dir = self.direction
        speed = self.translation_speed
        if self.direction is not None and now < self._kick_until:
            speed = max(speed, cfg.kick_speed)
        if pausing:
            speed = 0.0  # brake before reversing
        if self.direction == "right":
            trans = cfg.translation_sign * speed / 100
        elif self.direction == "left":
            trans = -cfg.translation_sign * speed / 100
        else:
            trans = 0.0
        self.rig.set_rotation(rot)
        self.rig.set_translation(trans)

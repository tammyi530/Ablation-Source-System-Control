"""Hardware access: real Raspberry Pi rig and a simulated rig for testing.

Both offer the same methods:
    set_rotation(throttle)     throttle in -1..1, 0 = stop
    set_translation(throttle)  throttle in -1..1, 0 = stop
    read_switches()            -> (left_hit, right_hit)
    close()
"""

import time


class PiRig:
    """Real hardware: Adafruit MotorHAT (DC motors) + two limit switches on GPIO."""

    def __init__(self, cfg):
        import board
        from adafruit_motorkit import MotorKit
        from gpiozero import Button

        self.cfg = cfg
        kit = MotorKit(address=0x60 + cfg.hat, i2c=board.I2C())
        self._rot = getattr(kit, f"motor{cfg.rotation_channel}")
        self._trans = getattr(kit, f"motor{cfg.translation_channel}")
        # pull_up=True: switch connects the GPIO to GND when closed.
        self._left = Button(cfg.left_gpio, pull_up=True, bounce_time=None)
        self._right = Button(cfg.right_gpio, pull_up=True, bounce_time=None)
        self.set_rotation(0)
        self.set_translation(0)

    def _hit(self, button):
        closed = button.is_pressed  # True = contact closed (GPIO pulled to GND)
        return closed if self.cfg.switch_type == "NO" else not closed

    def set_rotation(self, throttle):
        self._rot.throttle = _clip(throttle)

    def set_translation(self, throttle):
        self._trans.throttle = _clip(throttle)

    def read_switches(self):
        return self._hit(self._left), self._hit(self._right)

    def close(self):
        try:
            self.set_rotation(0)
            self.set_translation(0)
            self._rot.throttle = None   # release (coast)
            self._trans.throttle = None
        finally:
            self._left.close()
            self._right.close()


class SimRig:
    """Simulated rod on a lead screw, for testing without hardware.

    Position x goes from 0 (left switch) to length (right switch).
    A positive translation throttle moves the rod in direction `true_sign`
    (+1 = right). Set true_sign=-1 to simulate a motor wired the other way round.
    """

    def __init__(self, length=10.0, speed=1.0, start=5.0, true_sign=1, clock=time.monotonic,
                 breakaway=0.0):
        self.length = length
        self.speed = speed          # position units per second at throttle 1
        self.x = start
        self.true_sign = true_sign
        self.clock = clock
        self.rotation = 0.0
        self.translation = 0.0
        self.broken_switch = None   # "left" / "right" to simulate a dead switch
        self.breakaway = breakaway  # static friction: |throttle| needed to start moving
        self._moving = False
        self._t = clock()

    def _update(self):
        now = self.clock()
        dt = now - self._t
        self._t = now
        if abs(self.translation) >= self.breakaway and self.translation != 0:
            self._moving = True
        if self._moving:
            self.x += self.translation * self.true_sign * self.speed * dt
        # mechanical end stops a bit beyond the switches
        self.x = min(max(self.x, -0.5), self.length + 0.5)

    def set_rotation(self, throttle):
        self._update()
        self.rotation = _clip(throttle)

    def set_translation(self, throttle):
        self._update()
        new = _clip(throttle)
        if new == 0 or (new > 0) != (self.translation > 0):
            self._moving = False  # stopped or reversed: static friction again
        self.translation = new

    def read_switches(self):
        self._update()
        left = self.x <= 0 and self.broken_switch != "left"
        right = self.x >= self.length and self.broken_switch != "right"
        return left, right

    def close(self):
        self.rotation = 0.0
        self.translation = 0.0


def _clip(v):
    return max(-1.0, min(1.0, float(v)))

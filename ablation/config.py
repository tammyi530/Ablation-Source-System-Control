"""Load config.toml into a simple object."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass
class Config:
    hat: int = 4
    rotation_channel: int = 1
    translation_channel: int = 2
    rotation_sign: int = 1
    translation_sign: int = 1
    left_gpio: int = 17
    right_gpio: int = 27
    switch_type: str = "NO"
    rotation_speed: float = 50
    translation_speed: float = 50
    start_direction: str = "right"
    max_stroke_s: float = 120
    release_timeout_s: float = 5
    kick_speed: float = 100
    kick_time_s: float = 0.5
    reverse_pause_s: float = 0.2
    jog_time_s: float = 1.0
    override_max_s: float = 10
    poll_interval_s: float = 0.02
    debounce_samples: int = 5
    hit_samples: int = 2


def load(path=DEFAULT_PATH):
    with open(path, "rb") as f:
        d = tomllib.load(f)
    m, s, sc = d.get("motors", {}), d.get("switches", {}), d.get("scan", {})
    cfg = Config(
        hat=int(m.get("hat", 4)),
        rotation_channel=int(m.get("rotation_channel", 1)),
        translation_channel=int(m.get("translation_channel", 2)),
        rotation_sign=int(m.get("rotation_sign", 1)),
        translation_sign=int(m.get("translation_sign", 1)),
        left_gpio=int(s.get("left_gpio", 17)),
        right_gpio=int(s.get("right_gpio", 27)),
        switch_type=str(s.get("type", "NO")).upper(),
        rotation_speed=float(sc.get("rotation_speed", 50)),
        translation_speed=float(sc.get("translation_speed", 50)),
        start_direction=str(sc.get("start_direction", "right")).lower(),
        max_stroke_s=float(sc.get("max_stroke_s", 120)),
        release_timeout_s=float(sc.get("release_timeout_s", 5)),
        kick_speed=float(sc.get("kick_speed", 100)),
        kick_time_s=float(sc.get("kick_time_s", 0.5)),
        reverse_pause_s=float(sc.get("reverse_pause_s", 0.2)),
        jog_time_s=float(sc.get("jog_time_s", 1.0)),
        override_max_s=float(sc.get("override_max_s", 10)),
        poll_interval_s=float(sc.get("poll_interval_s", 0.02)),
        debounce_samples=int(sc.get("debounce_samples", 5)),
        hit_samples=int(sc.get("hit_samples", 2)),
    )
    validate(cfg)
    return cfg


def validate(cfg):
    if not 0 <= cfg.hat <= 31:
        raise ValueError("hat must be 0..31")
    for name in ("rotation_channel", "translation_channel"):
        if getattr(cfg, name) not in (1, 2, 3, 4):
            raise ValueError(f"{name} must be 1, 2, 3 or 4")
    if cfg.rotation_channel == cfg.translation_channel:
        raise ValueError("rotation_channel and translation_channel must differ")
    for name in ("rotation_sign", "translation_sign"):
        if getattr(cfg, name) not in (1, -1):
            raise ValueError(f"{name} must be 1 or -1")
    if cfg.left_gpio == cfg.right_gpio:
        raise ValueError("left_gpio and right_gpio must differ")
    if cfg.switch_type not in ("NO", "NC"):
        raise ValueError('switch type must be "NO" or "NC"')
    if cfg.start_direction not in ("left", "right"):
        raise ValueError('start_direction must be "left" or "right"')
    if cfg.override_max_s < 0:
        raise ValueError("override_max_s must be >= 0")
    if cfg.reverse_pause_s < 0:
        raise ValueError("reverse_pause_s must be >= 0")
    if cfg.kick_time_s < 0:
        raise ValueError("kick_time_s must be >= 0")
    for name in ("rotation_speed", "translation_speed", "kick_speed"):
        if not 0 <= getattr(cfg, name) <= 100:
            raise ValueError(f"{name} must be 0..100")

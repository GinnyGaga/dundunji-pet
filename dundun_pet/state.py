from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

from .config import PetConfig


class PetMode(str, Enum):
    IDLE = "idle"
    DRAGGING = "dragging"
    DANCING = "dancing"
    HAPPY = "happy"


DANCE_MESSAGES = [
    "该休息啦！起来伸个懒腰吧~",
    "盯屏幕很久啦，看看窗外远处吧！",
    "喝口温水，活动活动肩颈呀~",
    "眼睛累啦，闭眼深呼吸一下吧！",
    "墩墩鸡跳得都累啦，快去休息吧~",
]

POKE_MESSAGES = [
    "啾啾~ 我陪你一起加油！",
    "别太拼命啦，记得喝水哦~",
    "贴贴~ 摸摸墩墩鸡！",
    "咕咕哒~ 要保持好坐姿呀！",
]


@dataclass
class Particle:
    kind: str  # "note1", "note2", "sparkle", "heart"
    x: float   # normalized offset from chicken center (-1..1)
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    color: str
    phase: float = 0.0

    @property
    def progress(self) -> float:
        return min(1.0, max(0.0, 1.0 - self.life / max(self.max_life, 0.001)))

    @property
    def alpha(self) -> float:
        p = self.progress
        if p < 0.15:
            return p / 0.15
        if p > 0.7:
            return max(0.0, (1.0 - p) / 0.3)
        return 1.0


@dataclass
class PetState:
    config: PetConfig
    mode: PetMode = PetMode.IDLE
    reminder_paused: bool = False
    remaining_seconds: float = 0.0

    # Animation timers
    elapsed: float = 0.0
    mode_elapsed: float = 0.0

    # Smooth scale interpolation (1.0 normal -> config.dance_scale dancing)
    current_scale: float = 1.0
    scale_velocity: float = 0.0

    # Blinking
    blink_cooldown: float = 2.8
    blink_duration: float = 0.0

    # Drag inertia
    drag_tilt: float = 0.0
    target_drag_tilt: float = 0.0

    # Transient speech bubble & happy timer
    bubble_text: str = ""
    bubble_subtext: str = ""
    bubble_timer: float = 0.0
    happy_timer: float = 0.0

    # Dance reminder tracking
    dance_triggered_just_now: bool = False
    dance_message_index: int = 0
    dance_message_timer: float = 0.0
    particle_spawn_timer: float = 0.0
    particles: List[Particle] = field(default_factory=list)

    # Occasional dance twirl / spin state
    spin_cooldown: float = 1.4
    spin_progress: float = 0.0   # 0.0 when not spinning; advances 0 -> 1 during a spin
    spin_duration: float = 0.78
    spin_direction: float = 1.0  # +1.0 or -1.0
    spin_style: str = "twirl"    # "twirl" (3D turnaround) or "roll" (360° air spin)
    is_spinning: bool = False

    # Remember if user dragged the chicken while it was dancing
    _pre_drag_mode: PetMode = PetMode.IDLE

    def __post_init__(self) -> None:
        self.remaining_seconds = float(self.config.reminder_interval_minutes * 60)

    @property
    def target_scale(self) -> float:
        if self.mode == PetMode.DANCING:
            return self.config.dance_scale
        if self.mode == PetMode.DRAGGING and self._pre_drag_mode == PetMode.DANCING:
            return self.config.dance_scale
        return 1.0

    @property
    def is_blinking(self) -> bool:
        return self.blink_duration > 0.0

    @property
    def is_reminder_active(self) -> bool:
        return self.mode == PetMode.DANCING or (
            self.mode == PetMode.DRAGGING and self._pre_drag_mode == PetMode.DANCING
        )

    def show_transient_bubble(self, text: str, duration: float = 2.4) -> None:
        """Display a temporary status message without breaking an active dance reminder."""
        self.bubble_text = text
        if self.is_reminder_active:
            self.bubble_subtext = "点击墩墩鸡「我去休息啦」"
            # Let the normal dance reminder text cycle back shortly
            self.dance_message_timer = max(self.dance_message_timer, 2.4)
        else:
            self.bubble_subtext = ""
            self.bubble_timer = duration

    def reset_reminder_timer(self) -> None:
        self.remaining_seconds = float(self.config.reminder_interval_minutes * 60)

    def apply_config(self, new_config: PetConfig, reset_timer: bool = False) -> None:
        old_interval = self.config.reminder_interval_minutes
        self.config = new_config.clamp()
        if reset_timer or self.config.reminder_interval_minutes != old_interval:
            self.remaining_seconds = float(self.config.reminder_interval_minutes * 60)

    def start_dance_reminder(self, custom_message: Optional[str] = None) -> None:
        self.mode = PetMode.DANCING
        self.mode_elapsed = 0.0
        self.dance_triggered_just_now = True
        self.dance_message_index = 0
        self.dance_message_timer = 0.0
        self.bubble_text = custom_message or DANCE_MESSAGES[0]
        self.bubble_subtext = "点击墩墩鸡「我去休息啦」"
        self.bubble_timer = 0.0
        self.is_spinning = False
        self.spin_progress = 0.0
        self.spin_cooldown = 1.3
        self._spawn_celebration_burst(count=6, hearts=False)

    def acknowledge_reminder(self) -> None:
        self.mode = PetMode.HAPPY
        self.mode_elapsed = 0.0
        self.happy_timer = 2.6
        self.is_spinning = False
        self.spin_progress = 0.0
        self.bubble_text = "太棒啦！快去放松一下眼睛吧 ♡"
        self.bubble_subtext = f"下次提醒：{self.config.reminder_interval_minutes} 分钟后"
        self.bubble_timer = 2.6
        self.reset_reminder_timer()
        self._spawn_celebration_burst(count=7, hearts=True)

    def poke(self) -> None:
        if self.mode == PetMode.DANCING:
            self.acknowledge_reminder()
            return
        self.mode = PetMode.HAPPY
        self.mode_elapsed = 0.0
        self.happy_timer = 1.8
        self.bubble_text = random.choice(POKE_MESSAGES)
        self.bubble_subtext = ""
        self.bubble_timer = 2.2
        self._spawn_celebration_burst(count=4, hearts=True)

    def begin_drag(self) -> None:
        if self.mode != PetMode.DRAGGING:
            self._pre_drag_mode = self.mode
            self.mode = PetMode.DRAGGING
            self.mode_elapsed = 0.0
            self.target_drag_tilt = 0.0
            self.is_spinning = False
            self.spin_progress = 0.0

    def update_drag_motion(self, dx: float) -> None:
        # Lean opposite to drag direction for lively pendulum feel
        clamped = max(-24.0, min(24.0, -dx * 1.15))
        self.target_drag_tilt = clamped

    def end_drag(self) -> None:
        if self.mode != PetMode.DRAGGING:
            return
        self.target_drag_tilt = 0.0
        if self._pre_drag_mode == PetMode.DANCING:
            self.mode = PetMode.DANCING
        else:
            self.mode = PetMode.IDLE
        self.mode_elapsed = 0.0

    def step(self, dt: float) -> bool:
        """Advance animation & countdown by dt seconds.

        Returns True if dance reminder was newly triggered during this tick.
        """
        dt = max(0.0, min(0.1, dt))
        self.elapsed += dt
        self.mode_elapsed += dt
        self.dance_triggered_just_now = False

        # 1. Countdown timer (runs only when not already dancing and not paused)
        if not self.reminder_paused and not self.is_reminder_active:
            self.remaining_seconds -= dt
            if self.remaining_seconds <= 0.0:
                self.remaining_seconds = 0.0
                self.start_dance_reminder()

        # 2. Spring-damped smooth scaling
        stiffness = 68.0
        damping = 11.5
        force = (self.target_scale - self.current_scale) * stiffness
        self.scale_velocity += force * dt
        self.scale_velocity *= math.exp(-damping * dt)
        self.current_scale += self.scale_velocity * dt
        if abs(self.target_scale - self.current_scale) < 0.002 and abs(self.scale_velocity) < 0.005:
            self.current_scale = self.target_scale
            self.scale_velocity = 0.0

        # 3. Drag tilt smoothing
        self.drag_tilt += (self.target_drag_tilt - self.drag_tilt) * min(1.0, dt * 14.0)
        if self.mode != PetMode.DRAGGING:
            self.target_drag_tilt *= math.exp(-10.0 * dt)

        # 4. Natural blinking
        if self.blink_duration > 0.0:
            self.blink_duration = max(0.0, self.blink_duration - dt)
        else:
            self.blink_cooldown -= dt
            if self.blink_cooldown <= 0.0:
                self.blink_duration = 0.14
                self.blink_cooldown = random.uniform(2.6, 5.4)

        # 5. Happy state timeout
        if self.mode == PetMode.HAPPY:
            self.happy_timer -= dt
            if self.happy_timer <= 0.0:
                self.mode = PetMode.IDLE
                self.mode_elapsed = 0.0

        # 6. Transient speech bubble timer (for non-dancing messages)
        if self.mode != PetMode.DANCING and self.bubble_timer > 0.0:
            self.bubble_timer -= dt
            if self.bubble_timer <= 0.0:
                self.bubble_text = ""
                self.bubble_subtext = ""

        # 7. Dancing reminder cycling messages & continuous music particles
        if self.mode == PetMode.DANCING:
            self.dance_message_timer += dt
            if self.dance_message_timer >= 4.8:
                self.dance_message_timer = 0.0
                self.dance_message_index = (self.dance_message_index + 1) % len(DANCE_MESSAGES)
                self.bubble_text = DANCE_MESSAGES[self.dance_message_index]
                self.bubble_subtext = "点击墩墩鸡「我去休息啦」"

            self.particle_spawn_timer += dt
            if self.particle_spawn_timer >= 0.42:
                self.particle_spawn_timer = 0.0
                self._spawn_dance_particle()

            # Occasional playful spin / twirl during dancing
            if self.is_spinning:
                self.spin_progress += dt / max(self.spin_duration, 0.01)
                if self.spin_progress >= 1.0:
                    self.is_spinning = False
                    self.spin_progress = 0.0
                    self.spin_cooldown = random.uniform(2.4, 4.2)
            else:
                self.spin_cooldown -= dt
                if self.spin_cooldown <= 0.0:
                    self.is_spinning = True
                    self.spin_progress = 0.0
                    self.spin_direction = random.choice([-1.0, 1.0])
                    # Mostly cute 3D turnaround twirls, occasionally a 360° joyful roll
                    self.spin_style = "twirl" if random.random() < 0.68 else "roll"
                    self.spin_duration = 0.78 if self.spin_style == "twirl" else 0.64
                    self._spawn_celebration_burst(count=3, hearts=False)
        else:
            self.is_spinning = False
            self.spin_progress = 0.0

        # 8. Update floating particles
        alive: List[Particle] = []
        for p in self.particles:
            p.life -= dt
            if p.life > 0.0:
                p.phase += dt * 4.0
                p.x += (p.vx + math.sin(p.phase) * 0.12) * dt
                p.y += p.vy * dt
                alive.append(p)
        self.particles = alive

        return self.dance_triggered_just_now

    def _spawn_dance_particle(self) -> None:
        side = random.choice([-1.0, 1.0])
        kind = random.choice(["note1", "note2", "sparkle"])
        color = random.choice(["#FF6B6B", "#FF9F1C", "#FF5C8A", "#4CC9F0", "#FFD166"])
        max_life = random.uniform(1.1, 1.7)
        self.particles.append(
            Particle(
                kind=kind,
                x=side * random.uniform(0.35, 0.72),
                y=random.uniform(-0.35, 0.05),
                vx=side * random.uniform(0.08, 0.25),
                vy=random.uniform(-0.55, -0.32),
                life=max_life,
                max_life=max_life,
                size=random.uniform(0.85, 1.25),
                color=color,
                phase=random.uniform(0.0, math.tau),
            )
        )

    def _spawn_celebration_burst(self, count: int, hearts: bool) -> None:
        for _ in range(count):
            kind = "heart" if hearts else random.choice(["note1", "note2", "sparkle"])
            color = (
                random.choice(["#FF5C8A", "#FF758F", "#FF8FA3"])
                if hearts
                else random.choice(["#FF6B6B", "#FF9F1C", "#FFD166", "#4CC9F0"])
            )
            max_life = random.uniform(1.0, 1.6)
            self.particles.append(
                Particle(
                    kind=kind,
                    x=random.uniform(-0.55, 0.55),
                    y=random.uniform(-0.45, -0.05),
                    vx=random.uniform(-0.35, 0.35),
                    vy=random.uniform(-0.65, -0.35),
                    life=max_life,
                    max_life=max_life,
                    size=random.uniform(0.9, 1.3),
                    color=color,
                    phase=random.uniform(0.0, math.tau),
                )
            )

    def format_remaining_time(self) -> str:
        total = max(0, int(math.ceil(self.remaining_seconds)))
        mins, secs = divmod(total, 60)
        return f"{mins:02d}:{secs:02d}"

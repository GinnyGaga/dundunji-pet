from __future__ import annotations

import math
from dataclasses import dataclass

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from dundun_pet.config import DEFAULT_BODY_COLOR, PetConfig, normalize_hex_color
from dundun_pet.state import PetMode, PetState

# =============================================================================
# HARDCODED CANONICAL DUNDUN CHICKEN APPEARANCE (LOCKED)
# -----------------------------------------------------------------------------
# The geometry, proportions, and signature plush-3D features below lock the
# approved Dundun chicken design (teardrop plush body, single tilted orange
# crest, close-set big white eyes with slight inward pupils, tiny round orange
# beak, outward-sloping plump wings, 3-toed orange feet, fluffy back tail, and
# true volumetric 360-degree 3D rotation).
#
# DO NOT modify this specification unless the user explicitly asks to change
# specific character appearance details.
# =============================================================================


@dataclass(frozen=True)
class DundunAppearanceSpec:
    version: str = "plush-3d-v2"
    # Core scale & teardrop silhouette
    unit_scale: float = 0.44
    body_top_y: float = -0.80
    body_mid_width: float = 0.78
    body_bottom_y: float = 0.78
    body_profile_belly_shift: float = 0.045

    # Single upright-tilted orange crest
    crest_base_y: float = -0.77
    crest_tilt_deg: float = 11.0
    crest_height: float = 0.32

    # Signature close-set big white eyes + goofy inward pupils
    eye_y: float = -0.43
    eye_radius: float = 0.130
    eye_head_radius: float = 0.48
    eye_azimuth_rad: float = 0.265
    pupil_ratio: float = 0.45
    pupil_drag_ratio: float = 0.37
    pupil_inward_bias: float = 0.24

    # Tiny round protruding orange beak directly beneath the eyes
    beak_width: float = 0.088
    beak_height: float = 0.082
    beak_protrusion: float = 0.095
    beak_y_offset_eyes: float = 0.86

    # Outward-sloping short plump plush wings
    wing_pivot_x: float = 0.65
    wing_pivot_y: float = -0.07
    wing_rest_drop_rad: float = 0.88
    wing_len_base: float = 0.22
    wing_len_reach: float = 0.20
    wing_back_peek: float = 0.08
    wing_thickness: float = 0.132

    # Short orange legs & 3-toed webbed feet
    leg_hip_x: float = 0.34
    leg_hip_y: float = 0.72
    foot_y: float = 0.21

    # Back plush tail (visible during 3D rotation)
    tail_orbit_x: float = 0.74
    tail_y: float = 0.34

    # Locked signature colors (non-body parts stay constant across body color themes)
    orange_light: str = "#FFA547"
    orange_mid: str = "#F37E1D"
    orange_dark: str = "#BD4E05"
    eye_white: str = "#FBFBFE"
    eye_shadow: str = "#D0D3DC"
    pupil_color: str = "#201C1B"

    # True 3D volumetric spin guarantee (never squash the body horizontally)
    volumetric_3d_spin: bool = True


LOCKED_DUNDUN_APPEARANCE = DundunAppearanceSpec()

_PARTICLE_SYMBOLS = {
    "note1": "♪",
    "note2": "♫",
    "sparkle": "✦",
    "heart": "♥",
}


@dataclass(frozen=True)
class _ChickenPalette:
    base: QColor
    highlight: QColor
    specular: QColor
    shadow: QColor
    rim_shadow: QColor
    bounce_light: QColor
    wing_light: QColor
    wing_shadow: QColor
    soft_outline: QColor
    orange_light: QColor
    orange_mid: QColor
    orange_dark: QColor
    orange_outline: QColor
    eye_white: QColor
    eye_shadow: QColor
    pupil: QColor
    cheek: QColor
    is_dark: bool


def _derive_palette(hex_color: str) -> _ChickenPalette:
    base = QColor(normalize_hex_color(hex_color, DEFAULT_BODY_COLOR))
    h, s, l, _ = base.getHslF()
    h = max(0.0, h)
    is_dark = l < 0.36

    if is_dark:
        highlight = QColor.fromHslF(h, max(0.0, s * 0.72), min(1.0, l + 0.18))
        specular = QColor.fromHslF(h, max(0.0, s * 0.45), min(1.0, l + 0.30))
        shadow = QColor.fromHslF(h, min(1.0, s * 1.05), max(0.06, l - 0.12))
        rim_shadow = QColor.fromHslF(h, min(1.0, s * 1.12), max(0.03, l - 0.19))
        bounce_light = QColor.fromHslF(h, max(0.0, s * 0.65), min(1.0, l + 0.14), 0.55)
        wing_light = QColor.fromHslF(h, max(0.0, s * 0.80), min(1.0, l + 0.15))
        wing_shadow = QColor.fromHslF(h, min(1.0, s * 1.08), max(0.04, l - 0.15))
        soft_outline = QColor.fromHslF(h, min(1.0, s * 1.1), max(0.02, l - 0.22), 0.72)
        cheek = QColor(255, 142, 162, 130)
    else:
        highlight = QColor.fromHslF(h, max(0.0, s * 0.60), min(0.99, l + 0.08))
        specular = QColor.fromHslF(h, max(0.0, s * 0.32), min(1.0, l + 0.15))
        shadow = QColor.fromHslF(h, min(1.0, s * 1.15 + 0.05), max(0.24, l - 0.13))
        rim_shadow = QColor.fromHslF(h, min(1.0, s * 1.22 + 0.06), max(0.18, l - 0.22))
        bounce_light = QColor.fromHslF(h, max(0.0, s * 0.45), min(0.99, l + 0.10), 0.65)
        wing_light = QColor.fromHslF(h, max(0.0, s * 0.65), min(0.99, l + 0.07))
        wing_shadow = QColor.fromHslF(h, min(1.0, s * 1.16 + 0.05), max(0.20, l - 0.17))
        soft_outline = QColor.fromHslF(h, min(1.0, s * 0.95 + 0.05), max(0.18, l - 0.30), 0.48)
        cheek = QColor(255, 148, 162, 110)

    return _ChickenPalette(
        base=base,
        highlight=highlight,
        specular=specular,
        shadow=shadow,
        rim_shadow=rim_shadow,
        bounce_light=bounce_light,
        wing_light=wing_light,
        wing_shadow=wing_shadow,
        soft_outline=soft_outline,
        orange_light=QColor(LOCKED_DUNDUN_APPEARANCE.orange_light),
        orange_mid=QColor(LOCKED_DUNDUN_APPEARANCE.orange_mid),
        orange_dark=QColor(LOCKED_DUNDUN_APPEARANCE.orange_dark),
        orange_outline=QColor(148, 62, 8, 140),
        eye_white=QColor(LOCKED_DUNDUN_APPEARANCE.eye_white),
        eye_shadow=QColor(LOCKED_DUNDUN_APPEARANCE.eye_shadow),
        pupil=QColor(LOCKED_DUNDUN_APPEARANCE.pupil_color),
        cheek=cheek,
        is_dark=is_dark,
    )


class DundunChickenRenderer:
    BUBBLE_PAD_X = 14
    BUBBLE_PAD_Y = 9
    BUBBLE_LINE_GAP = 4
    BUBBLE_TAIL_HEIGHT = 8
    BUBBLE_MIN_WIDTH = 96.0

    @staticmethod
    def _bubble_fonts(is_urgent: bool) -> tuple[QFont, QFont]:
        main_font = QFont("Microsoft YaHei UI", 10 if is_urgent else 9)
        main_font.setWeight(QFont.Weight.DemiBold if is_urgent else QFont.Weight.Medium)
        sub_font = QFont("Microsoft YaHei UI", 8)
        sub_font.setWeight(QFont.Weight.Medium)
        return main_font, sub_font

    @classmethod
    def measure_bubble_size(
        cls,
        text: str,
        subtext: str = "",
        is_urgent: bool = False,
    ) -> tuple[float, float]:
        if not text and not subtext:
            return (0.0, 0.0)

        main_font, sub_font = cls._bubble_fonts(is_urgent)
        main_fm = QFontMetrics(main_font)
        sub_fm = QFontMetrics(sub_font)

        content_w = 0
        content_h = 0

        if text:
            content_w = max(content_w, main_fm.horizontalAdvance(text))
            content_h += main_fm.height()
        if subtext:
            if content_h > 0:
                content_h += cls.BUBBLE_LINE_GAP
            content_w = max(content_w, sub_fm.horizontalAdvance(subtext))
            content_h += sub_fm.height()

        width = max(cls.BUBBLE_MIN_WIDTH, float(content_w + cls.BUBBLE_PAD_X * 2 + 4))
        height = float(content_h + cls.BUBBLE_PAD_Y * 2 + cls.BUBBLE_TAIL_HEIGHT)
        return (width, height)

    def draw(
        self,
        painter: QPainter,
        canvas_rect: QRectF,
        state: PetState,
        chicken_size: float,
        chicken_center: QPointF,
        show_bubble: bool = True,
        yaw_override: float | None = None,
    ) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        palette = _derive_palette(state.config.body_color)
        t = state.elapsed
        mode = state.mode

        bounce_y = 0.0
        squash_x = 1.0
        squash_y = 1.0
        tilt_deg = 0.0
        wing_flap = 0.0
        step_phase = 0.0
        crest_sway = 0.0
        yaw_rad = 0.0  # True 3D Y-axis rotation angle in radians (0 = front, pi = back)

        if mode == PetMode.IDLE:
            breath = math.sin(t * 2.5)
            squash_x = 1.0 + 0.020 * breath
            squash_y = 1.0 - 0.020 * breath
            wing_flap = 3.5 * math.sin(t * 2.5 - 0.4)
            crest_sway = 2.5 * math.sin(t * 2.5 - 0.8)
        elif mode == PetMode.DANCING:
            beat = t * 9.0
            hop = abs(math.sin(beat))
            bounce_y = -hop * chicken_size * 0.12
            squash_x = 1.0 + 0.055 * math.cos(beat * 2.0)
            squash_y = 1.0 - 0.055 * math.cos(beat * 2.0)
            tilt_deg = 7.5 * math.sin(beat * 0.5)
            wing_flap = 28.0 * math.sin(beat * 1.5)
            step_phase = math.sin(beat)
            crest_sway = 9.0 * math.sin(beat)
            # Playful rhythmic 3D body twist while dancing!
            yaw_rad = 0.30 * math.sin(beat * 0.5)
        elif mode == PetMode.HAPPY:
            hop = abs(math.sin(t * 10.5))
            bounce_y = -hop * chicken_size * 0.10
            squash_x = 1.0 + 0.045 * math.cos(t * 21.0)
            squash_y = 1.0 - 0.045 * math.cos(t * 21.0)
            wing_flap = 34.0 + 10.0 * math.sin(t * 14.0)
            crest_sway = 6.0 * math.sin(t * 12.0)
            yaw_rad = 0.16 * math.sin(t * 6.5)
        elif mode == PetMode.DRAGGING:
            bounce_y = -chicken_size * 0.04
            tilt_deg = state.drag_tilt + 4.5 * math.sin(t * 18.0)
            wing_flap = 38.0 * math.sin(t * 26.0)
            squash_x = 0.96
            squash_y = 1.05
            crest_sway = -state.drag_tilt * 0.45
            # Slight 3D turn following drag momentum
            yaw_rad = max(-0.45, min(0.45, -state.drag_tilt * 0.018))

        # True 3D 360-degree volumetric spin during dance (never flattens into a thin card!)
        if state.is_spinning:
            p = max(0.0, min(1.0, state.spin_progress))
            # Smooth ease-in-out angular velocity for lively physical spin
            eased_p = p - 0.08 * math.sin(p * math.tau) / math.tau
            yaw_rad = eased_p * math.tau * state.spin_direction
            bounce_y -= math.sin(p * math.pi) * chicken_size * 0.18
            if state.spin_style == "roll":
                # Joyful tilted 3D pirouette hop (keeps 3D body volume while leaning dynamically)
                tilt_deg = 22.0 * math.sin(p * math.tau) * state.spin_direction
                wing_flap = 38.0 * math.sin(p * math.pi * 3.0)
            else:
                tilt_deg = 10.0 * math.sin(p * math.pi) * state.spin_direction
                wing_flap = 26.0 * math.sin(p * math.pi * 2.0)

        if yaw_override is not None:
            yaw_rad = yaw_override

        # Soft glowing aura when dancing
        if mode == PetMode.DANCING:
            self._draw_dance_glow(painter, chicken_center, chicken_size, palette, t)

        # Ground contact shadow
        shadow_scale = 0.70 if mode == PetMode.DRAGGING else max(0.58, 1.0 + bounce_y / (chicken_size * 0.55))
        self._draw_shadow(painter, chicken_center, chicken_size, shadow_scale)

        # Draw true 3D volumetric chicken character (no flat horizontal squash!)
        painter.save()
        painter.translate(chicken_center.x(), chicken_center.y() + bounce_y)
        painter.rotate(tilt_deg)
        painter.scale(squash_x, squash_y)
        self._draw_chicken_3d(
            painter=painter,
            size=chicken_size,
            palette=palette,
            mode=mode,
            is_blinking=state.is_blinking,
            wing_flap=wing_flap,
            step_phase=step_phase,
            crest_sway=crest_sway,
            yaw_rad=yaw_rad,
            elapsed=t,
        )
        painter.restore()

        # Draw floating particles (notes / hearts / sparkles)
        self._draw_particles(painter, chicken_center, chicken_size, state)

        # Draw speech bubble above the chicken
        if show_bubble and (state.bubble_text or state.bubble_subtext):
            self._draw_bubble(
                painter=painter,
                canvas_rect=canvas_rect,
                chicken_center=chicken_center,
                chicken_size=chicken_size,
                text=state.bubble_text,
                subtext=state.bubble_subtext,
                is_urgent=(mode == PetMode.DANCING),
            )

        painter.restore()

    def _draw_dance_glow(
        self,
        painter: QPainter,
        center: QPointF,
        size: float,
        palette: _ChickenPalette,
        t: float,
    ) -> None:
        pulse = 1.0 + 0.08 * math.sin(t * 6.0)
        radius = size * 0.68 * pulse
        grad = QRadialGradient(center, radius)
        glow_core = QColor("#FFE37A") if not palette.is_dark else QColor("#B794F4")
        glow_core.setAlpha(105)
        glow_mid = QColor("#FFADCB")
        glow_mid.setAlpha(45)
        glow_edge = QColor(255, 255, 255, 0)
        grad.setColorAt(0.0, glow_core)
        grad.setColorAt(0.6, glow_mid)
        grad.setColorAt(1.0, glow_edge)

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(center, radius, radius * 0.92)
        painter.restore()

    def _draw_shadow(
        self,
        painter: QPainter,
        center: QPointF,
        size: float,
        scale: float,
    ) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        rx = size * 0.37 * scale
        ry = size * 0.082 * scale
        shadow_center = QPointF(center.x(), center.y() + size * 0.45)
        grad = QRadialGradient(shadow_center, rx)
        grad.setColorAt(0.0, QColor(45, 34, 24, 68))
        grad.setColorAt(0.70, QColor(45, 34, 24, 24))
        grad.setColorAt(1.0, QColor(45, 34, 24, 0))
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(shadow_center, rx, ry)
        painter.restore()

    def _body_path(self, r: float, yaw_rad: float) -> QPainterPath:
        """Axisymmetric 3D plush teardrop body with subtle front/back fullness shift in profile."""
        spec = LOCKED_DUNDUN_APPEARANCE
        belly_shift = math.sin(yaw_rad) * r * spec.body_profile_belly_shift
        top_y = r * spec.body_top_y
        mid_w = r * spec.body_mid_width
        bot_y = r * spec.body_bottom_y
        path = QPainterPath()
        path.moveTo(0.0, top_y)
        path.cubicTo(
            r * 0.34 + belly_shift * 0.3, -r * 0.78,
            r * 0.72 + belly_shift * 0.8, -r * 0.34,
            mid_w + belly_shift, r * 0.16,
        )
        path.cubicTo(
            r * 0.84 + belly_shift * 0.7, r * 0.64,
            r * 0.48 + belly_shift * 0.3, bot_y,
            0.0, bot_y,
        )
        path.cubicTo(
            -r * 0.48 + belly_shift * 0.3, bot_y,
            -r * 0.84 + belly_shift * 0.7, r * 0.64,
            -mid_w + belly_shift, r * 0.16,
        )
        path.cubicTo(
            -r * 0.72 + belly_shift * 0.8, -r * 0.34,
            -r * 0.34 + belly_shift * 0.3, -r * 0.78,
            0.0, top_y,
        )
        path.closeSubpath()
        return path

    def _draw_chicken_3d(
        self,
        painter: QPainter,
        size: float,
        palette: _ChickenPalette,
        mode: PetMode,
        is_blinking: bool,
        wing_flap: float,
        step_phase: float,
        crest_sway: float,
        yaw_rad: float,
        elapsed: float,
    ) -> None:
        r = size * LOCKED_DUNDUN_APPEARANCE.unit_scale
        soft_pen_w = max(0.95, size * 0.013)
        soft_pen = QPen(
            palette.soft_outline,
            soft_pen_w,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )

        # Normalize yaw into [-pi, pi]
        yaw = math.atan2(math.sin(yaw_rad), math.cos(yaw_rad))
        front_z = math.cos(yaw)
        back_z = -front_z

        # Compute 3D orbital angles & depths (z > 0 is in front of body center, z < 0 is behind)
        # Left side sits at -90 deg (-pi/2), right side at +90 deg (+pi/2)
        left_angle = -math.pi * 0.5 + yaw
        right_angle = math.pi * 0.5 + yaw
        left_z = math.cos(left_angle)   # = sin(yaw)
        right_z = math.cos(right_angle) # = -sin(yaw)

        # 1. Back-sorted legs (draw both legs under belly, far leg behind near leg)
        left_lift = -abs(max(0.0, step_phase)) * r * 0.12 if mode == PetMode.DANCING else 0.0
        right_lift = -abs(min(0.0, step_phase)) * r * 0.12 if mode == PetMode.DANCING else 0.0
        legs = [
            (left_z, -1, left_angle, left_lift),
            (right_z, 1, right_angle, right_lift),
        ]
        legs.sort(key=lambda item: item[0])
        for z_val, side, angle, lift in legs:
            self._draw_leg_3d(painter, r, palette, mode, side, angle, z_val, yaw, lift, elapsed)

        # 2. Parts strictly BEHIND the 3D body (z < 0)
        behind_parts: list[tuple[float, str]] = []
        if left_z < -0.02:
            behind_parts.append((left_z, "wing_l"))
        if right_z < -0.02:
            behind_parts.append((right_z, "wing_r"))
        if back_z < 0.0 and back_z > -0.65:
            behind_parts.append((back_z, "tail"))
        behind_parts.sort(key=lambda item: item[0])

        for _z, tag in behind_parts:
            if tag == "wing_l":
                self._draw_wing_3d(painter, r, palette, soft_pen, -1, left_angle, left_z, -wing_flap)
            elif tag == "wing_r":
                self._draw_wing_3d(painter, r, palette, soft_pen, 1, right_angle, right_z, wing_flap)
            elif tag == "tail":
                self._draw_tail_3d(painter, r, palette, soft_pen, yaw, back_z)

        # 3. Top orange crest (3D curved tuft perched on the crown)
        self._draw_crest_3d(painter, r, palette, yaw, crest_sway)

        # 4. Volumetric 3D teardrop plush body (always plump & spherical, never flattens!)
        body_path = self._body_path(r, yaw)
        self._draw_body_3d(painter, r, body_path, palette, soft_pen, yaw, left_z, right_z, left_angle, right_angle)

        # 5. Parts IN FRONT OF the 3D body (depth-sorted: closer parts draw on top)
        front_parts: list[tuple[float, str]] = []
        if left_z >= -0.02:
            front_parts.append((left_z, "wing_l"))
        if right_z >= -0.02:
            front_parts.append((right_z, "wing_r"))
        if back_z >= 0.0:
            front_parts.append((back_z, "tail"))
        # Face stays visible all the way past 90° profile so eyes & protruding beak wrap smoothly around the silhouette
        if front_z > -0.26:
            front_parts.append((front_z + 0.15, "face"))

        front_parts.sort(key=lambda item: item[0])
        for _z, tag in front_parts:
            if tag == "wing_l":
                self._draw_wing_3d(painter, r, palette, soft_pen, -1, left_angle, left_z, -wing_flap)
            elif tag == "wing_r":
                self._draw_wing_3d(painter, r, palette, soft_pen, 1, right_angle, right_z, wing_flap)
            elif tag == "tail":
                self._draw_tail_3d(painter, r, palette, soft_pen, yaw, back_z)
            elif tag == "face":
                self._draw_face_3d(painter, r, palette, mode, is_blinking, yaw, elapsed)

    def _draw_body_3d(
        self,
        painter: QPainter,
        r: float,
        body_path: QPainterPath,
        palette: _ChickenPalette,
        soft_pen: QPen,
        yaw: float,
        left_z: float,
        right_z: float,
        left_angle: float,
        right_angle: float,
    ) -> None:
        # Primary volumetric studio lighting (key light from upper-right-front)
        light_x = r * 0.24
        light_y = -r * 0.26
        body_grad = QRadialGradient(QPointF(light_x, light_y), r * 1.32)
        body_grad.setColorAt(0.0, palette.specular)
        body_grad.setColorAt(0.24, palette.highlight)
        body_grad.setColorAt(0.56, palette.base)
        body_grad.setColorAt(0.84, palette.shadow)
        body_grad.setColorAt(1.0, palette.rim_shadow)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(body_grad))
        painter.drawPath(body_path)

        # Clipped multi-pass 3D shading inside the plush volume
        painter.save()
        painter.setClipPath(body_path)

        # Pass A: Lower-left core shadow + floor ambient occlusion
        ao_grad = QLinearGradient(-r * 0.85, r * 0.82, r * 0.45, -r * 0.55)
        shade_col = QColor(palette.rim_shadow)
        shade_col.setAlpha(115 if not palette.is_dark else 135)
        ao_grad.setColorAt(0.0, shade_col)
        ao_grad.setColorAt(0.38, QColor(palette.shadow.red(), palette.shadow.green(), palette.shadow.blue(), 22))
        ao_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(ao_grad))
        painter.drawPath(body_path)

        # Pass B: Subtle bottom ambient bounce light for tactile 3D roundness
        bounce = QRadialGradient(QPointF(0.0, r * 0.78), r * 0.62)
        bounce.setColorAt(0.0, palette.bounce_light)
        bounce.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(bounce))
        painter.drawEllipse(QPointF(0.0, r * 0.72), r * 0.58, r * 0.26)

        # Pass C: Soft plush specular sheen near upper-right crown
        sheen = QRadialGradient(QPointF(r * 0.20, -r * 0.34), r * 0.46)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 92 if not palette.is_dark else 42))
        sheen.setColorAt(0.6, QColor(255, 255, 255, 24 if not palette.is_dark else 10))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(sheen))
        painter.drawEllipse(QPointF(r * 0.20, -r * 0.34), r * 0.44, r * 0.36)

        # Pass D: Very subtle rotating plush seam highlight for 3D surface continuity from behind
        seam_x = math.sin(yaw + math.pi) * r * 0.58
        if math.cos(yaw + math.pi) > 0.0:
            seam_alpha = int(24 * max(0.0, math.cos(yaw + math.pi)))
            seam_pen = QPen(
                QColor(palette.rim_shadow.red(), palette.rim_shadow.green(), palette.rim_shadow.blue(), seam_alpha),
                max(0.9, r * 0.018),
            )
            painter.setPen(seam_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            seam = QPainterPath()
            seam.moveTo(seam_x * 0.45, -r * 0.68)
            seam.quadTo(seam_x * 1.12, r * 0.05, seam_x * 0.85, r * 0.75)
            painter.drawPath(seam)

        # Pass E: Cast shadow on belly from whichever wing is currently swinging in front of body
        painter.setPen(Qt.PenStyle.NoPen)
        for z_val, angle in ((left_z, left_angle), (right_z, right_angle)):
            if z_val > 0.15:
                sx = math.sin(angle) * r * 0.62
                sy = r * 0.12
                w_shadow = QColor(palette.rim_shadow)
                w_shadow.setAlpha(int(75 * z_val))
                painter.setBrush(w_shadow)
                painter.drawEllipse(QPointF(sx, sy), r * 0.22, r * 0.26)

        painter.restore()

        # Soft outer contour for crisp desktop readability
        painter.setPen(soft_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(body_path)

    def _draw_crest_3d(
        self,
        painter: QPainter,
        r: float,
        palette: _ChickenPalette,
        yaw: float,
        sway_deg: float,
    ) -> None:
        spec = LOCKED_DUNDUN_APPEARANCE
        painter.save()
        lean_x = math.cos(yaw)
        offset_x = -r * 0.01 * lean_x
        painter.translate(offset_x, r * spec.crest_base_y)
        painter.rotate(spec.crest_tilt_deg * lean_x + sway_deg)

        crest = QPainterPath()
        crest.moveTo(-r * 0.046, r * 0.04)
        crest.cubicTo(-r * 0.074, -r * 0.12, -r * 0.064, -r * 0.29, 0.0, -r * spec.crest_height)
        crest.cubicTo(r * 0.072, -r * 0.30, r * 0.078, -r * 0.13, r * 0.044, r * 0.04)
        crest.closeSubpath()

        grad = QRadialGradient(QPointF(r * 0.015, -r * 0.19), r * 0.24)
        grad.setColorAt(0.0, palette.orange_light)
        grad.setColorAt(0.60, palette.orange_mid)
        grad.setColorAt(1.0, palette.orange_dark)

        painter.setPen(QPen(palette.orange_outline, max(0.9, r * 0.022)))
        painter.setBrush(QBrush(grad))
        painter.drawPath(crest)
        painter.restore()

    def _draw_tail_3d(
        self,
        painter: QPainter,
        r: float,
        palette: _ChickenPalette,
        soft_pen: QPen,
        yaw: float,
        back_z: float,
    ) -> None:
        """Cute plump 3D plush tail tuft on the lower back, visible as the chick spins around."""
        spec = LOCKED_DUNDUN_APPEARANCE
        painter.save()
        tail_angle = yaw + math.pi
        sin_t = math.sin(tail_angle)
        tx = sin_t * r * spec.tail_orbit_x
        ty = r * spec.tail_y - max(0.0, back_z) * r * 0.04

        painter.translate(tx, ty)
        # Point outward when seen in side profile; round plump tuft when seen straight from behind
        profile_factor = abs(sin_t)
        side_dir = 1.0 if sin_t >= 0.0 else -1.0
        scale = 0.88 + 0.16 * max(0.0, back_z)
        painter.scale(scale, scale)

        tail_path = QPainterPath()
        if profile_factor > 0.25:
            # Side-sticking cute teardrop tail puff
            tail_path.moveTo(-side_dir * r * 0.06, -r * 0.11)
            tail_path.cubicTo(
                side_dir * r * 0.16 * profile_factor, -r * 0.19,
                side_dir * r * 0.28 * profile_factor, -r * 0.04,
                side_dir * r * 0.18 * profile_factor, r * 0.09,
            )
            tail_path.cubicTo(
                side_dir * r * 0.06, r * 0.16,
                -side_dir * r * 0.08, r * 0.11,
                -side_dir * r * 0.06, -r * 0.11,
            )
            tail_path.closeSubpath()
        else:
            tail_path.addEllipse(QPointF(0.0, 0.0), r * 0.14, r * 0.115)

        grad = QRadialGradient(QPointF(r * 0.03, -r * 0.04), r * 0.22)
        grad.setColorAt(0.0, palette.highlight)
        grad.setColorAt(0.65, palette.base)
        grad.setColorAt(1.0, palette.shadow)

        painter.setPen(soft_pen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(tail_path)
        painter.restore()

    def _draw_wing_3d(
        self,
        painter: QPainter,
        r: float,
        palette: _ChickenPalette,
        soft_pen: QPen,
        side: int,
        angle: float,
        z_val: float,
        flap_deg: float,
    ) -> None:
        """Plump 3D wing orbiting around the shoulder ring with true foreshortening and depth scaling."""
        spec = LOCKED_DUNDUN_APPEARANCE
        painter.save()
        sin_a = math.sin(angle)  # Horizontal position on shoulder ring (-1 left .. +1 right)
        pivot_x = sin_a * r * spec.wing_pivot_x
        pivot_y = r * spec.wing_pivot_y + z_val * r * 0.045
        depth_scale = 1.0 + 0.10 * z_val

        painter.translate(pivot_x, pivot_y)
        painter.scale(depth_scale, depth_scale)

        horiz_reach = sin_a
        reach_abs = abs(horiz_reach)
        out_dir = 1.0 if horiz_reach >= 0.0 else -1.0

        flap_rad = math.radians(flap_deg)
        rest_drop = spec.wing_rest_drop_rad
        eff_angle = rest_drop + flap_rad * (0.45 + 0.55 * reach_abs)

        # Wing tip coordinates in local space (short, plump, rounded plush arms)
        back_peek = spec.wing_back_peek if z_val < -0.15 else 0.0
        wing_len = r * (spec.wing_len_base + (spec.wing_len_reach + back_peek) * reach_abs)
        # In pure side view (reach_abs ~ 0), lean wing tip slightly backward for a natural teardrop sleeve
        side_lean = -math.sin(angle + side * math.pi * 0.5) * r * 0.08 * (1.0 - reach_abs)
        tip_x = horiz_reach * wing_len * math.cos(eff_angle * 0.72) + side_lean
        tip_y = wing_len * math.sin(eff_angle) + r * 0.06 * (1.0 - reach_abs)
        wing_thick = r * (spec.wing_thickness + 0.010 * (1.0 - reach_abs))

        # Construct plump volumetric wing capsule from pivot (0,0) to (tip_x, tip_y)
        dx = tip_x
        dy = tip_y
        dist = max(r * 0.14, math.hypot(dx, dy))
        ux, uy = dx / dist, dy / dist
        # Perpendicular vector
        nx, ny = -uy, ux

        wing = QPainterPath()
        wing.moveTo(nx * wing_thick * 0.72, ny * wing_thick * 0.72)
        wing.cubicTo(
            dx * 0.45 + nx * wing_thick * 1.12, dy * 0.45 + ny * wing_thick * 1.12,
            dx * 0.98 + nx * wing_thick * 0.85, dy * 0.98 + ny * wing_thick * 0.85,
            dx + ux * wing_thick * 0.35, dy + uy * wing_thick * 0.35,
        )
        wing.cubicTo(
            dx * 0.98 - nx * wing_thick * 0.85, dy * 0.98 - ny * wing_thick * 0.85,
            dx * 0.45 - nx * wing_thick * 1.12, dy * 0.45 - ny * wing_thick * 1.12,
            -nx * wing_thick * 0.72, -ny * wing_thick * 0.72,
        )
        wing.quadTo(-ux * wing_thick * 0.42, -uy * wing_thick * 0.42, nx * wing_thick * 0.72, ny * wing_thick * 0.72)
        wing.closeSubpath()

        # 3D shading shifts brighter when wing is in front / facing light, darker when behind
        grad = QRadialGradient(
            QPointF(dx * 0.35 + out_dir * r * 0.03, dy * 0.25 - r * 0.06),
            max(dist, r * 0.35) * 1.15,
        )
        if z_val < -0.1:
            grad.setColorAt(0.0, palette.base)
            grad.setColorAt(0.65, palette.shadow)
            grad.setColorAt(1.0, palette.rim_shadow)
        else:
            grad.setColorAt(0.0, palette.wing_light)
            grad.setColorAt(0.55, palette.base)
            grad.setColorAt(1.0, palette.wing_shadow)

        painter.setPen(soft_pen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(wing)
        painter.restore()

    def _draw_leg_3d(
        self,
        painter: QPainter,
        r: float,
        palette: _ChickenPalette,
        mode: PetMode,
        side: int,
        angle: float,
        z_val: float,
        yaw: float,
        lift: float,
        elapsed: float,
    ) -> None:
        """3D orbiting orange chick leg & three-toed foot with perspective depth and facing rotation."""
        painter.save()
        orange_pen = QPen(
            palette.orange_outline,
            max(0.9, r * 0.023),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )

        # Orbit hip around bottom of plump belly
        spec = LOCKED_DUNDUN_APPEARANCE
        hip_x = math.sin(angle) * r * spec.leg_hip_x
        hip_y = r * spec.leg_hip_y + z_val * r * 0.045 + lift
        depth_scale = 1.0 + 0.08 * z_val

        painter.translate(hip_x, hip_y)
        painter.scale(depth_scale, depth_scale)

        if mode == PetMode.DRAGGING:
            dangle_sway = 14.0 * math.sin(elapsed * 22.0)
            painter.rotate(side * 8.0 + dangle_sway * side)

        # Cylindrical orange plush leg
        leg_path = QPainterPath()
        leg_path.moveTo(-r * 0.052, -r * 0.06)
        leg_path.lineTo(r * 0.052, -r * 0.06)
        leg_path.lineTo(r * 0.048, r * 0.19)
        leg_path.lineTo(-r * 0.048, r * 0.19)
        leg_path.closeSubpath()

        leg_grad = QLinearGradient(-r * 0.06, 0.0, r * 0.06, r * 0.18)
        leg_grad.setColorAt(0.0, palette.orange_light if z_val >= 0 else palette.orange_mid)
        leg_grad.setColorAt(0.60, palette.orange_mid)
        leg_grad.setColorAt(1.0, palette.orange_dark)
        painter.setPen(orange_pen)
        painter.setBrush(QBrush(leg_grad))
        painter.drawPath(leg_path)

        # 3D Foot orientation: toes point forward along +sin(yaw) horizontally!
        foot_y = r * spec.foot_y
        sin_y = math.sin(yaw)
        cos_y = math.cos(yaw)
        # Toe-forward shift along screen X when seen in side profile
        toe_shift_x = sin_y * r * 0.11

        foot_path = QPainterPath()
        if abs(cos_y) > 0.35:
            # Front or back 3-toed splayed view (slightly foreshortened as yaw increases)
            spread = 0.65 + 0.35 * abs(cos_y)
            cx = toe_shift_x * 0.6
            foot_path.moveTo(cx - r * 0.08 * spread, foot_y - r * 0.04)
            foot_path.cubicTo(
                cx - r * 0.23 * spread, foot_y - r * 0.05,
                cx - r * 0.26 * spread, foot_y + r * 0.06,
                cx - r * 0.12 * spread, foot_y + r * 0.09,
            )
            foot_path.quadTo(cx - r * 0.08 * spread, foot_y + r * 0.08, cx - r * 0.06 * spread, foot_y + r * 0.11)
            foot_path.cubicTo(
                cx - r * 0.02 * spread, foot_y + r * 0.155,
                cx + r * 0.04 * spread, foot_y + r * 0.155,
                cx + r * 0.07 * spread, foot_y + r * 0.11,
            )
            foot_path.quadTo(cx + r * 0.09 * spread, foot_y + r * 0.08, cx + r * 0.13 * spread, foot_y + r * 0.09)
            foot_path.cubicTo(
                cx + r * 0.26 * spread, foot_y + r * 0.06,
                cx + r * 0.23 * spread, foot_y - r * 0.05,
                cx + r * 0.08 * spread, foot_y - r * 0.04,
            )
            foot_path.quadTo(cx, foot_y - r * 0.08, cx - r * 0.08 * spread, foot_y - r * 0.04)
            foot_path.closeSubpath()
        else:
            # Side profile foot pointing in direction of sin_y!
            fdir = 1.0 if sin_y >= 0.0 else -1.0
            foot_path.moveTo(-fdir * r * 0.09, foot_y - r * 0.04)
            foot_path.cubicTo(
                fdir * r * 0.06, foot_y - r * 0.06,
                fdir * r * 0.27, foot_y - r * 0.01,
                fdir * r * 0.25, foot_y + r * 0.08,
            )
            foot_path.cubicTo(
                fdir * r * 0.20, foot_y + r * 0.14,
                -fdir * r * 0.06, foot_y + r * 0.13,
                -fdir * r * 0.12, foot_y + r * 0.07,
            )
            foot_path.quadTo(-fdir * r * 0.14, foot_y - r * 0.01, -fdir * r * 0.09, foot_y - r * 0.04)
            foot_path.closeSubpath()

        foot_grad = QRadialGradient(QPointF(toe_shift_x * 0.3, foot_y - r * 0.02), r * 0.24)
        foot_grad.setColorAt(0.0, palette.orange_light)
        foot_grad.setColorAt(0.60, palette.orange_mid)
        foot_grad.setColorAt(1.0, palette.orange_dark)

        painter.setBrush(QBrush(foot_grad))
        painter.drawPath(foot_path)
        painter.restore()

    def _draw_face_3d(
        self,
        painter: QPainter,
        r: float,
        palette: _ChickenPalette,
        mode: PetMode,
        is_blinking: bool,
        yaw: float,
        elapsed: float,
    ) -> None:
        """True 3D curved-surface projection for close-set plush eyes, cheeks, and protruding beak."""
        spec = LOCKED_DUNDUN_APPEARANCE
        eye_y = r * spec.eye_y
        eye_r = r * spec.eye_radius
        head_radius = r * spec.eye_head_radius
        eye_azimuth = spec.eye_azimuth_rad

        # Project both eyes onto the 3D surface of the upper teardrop cone
        eye_specs = []
        for side in (-1, 1):
            a = side * eye_azimuth + yaw
            ez = math.cos(a)
            if ez <= -0.18:
                continue
            ex = math.sin(a) * head_radius
            ey = eye_y + (r * 0.006 if side == -1 else 0.0) - (1.0 - max(0.0, ez)) * r * 0.015
            # Spherical eyeball keeps partial thickness even at grazing profile angles
            rx = eye_r * (0.38 + 0.62 * max(0.0, ez))
            ry = eye_r * (0.94 + 0.04 * max(0.0, ez))
            eye_specs.append((ez, side, a, ex, ey, rx, ry))

        # Project protruding orange beak slightly farther out than the head surface (true 3D nose protrusion!)
        beak_z = math.cos(yaw)
        beak_visible = beak_z > -0.22
        beak_radius = head_radius + r * spec.beak_protrusion
        beak_x = math.sin(yaw) * beak_radius
        beak_y = eye_y + eye_r * spec.beak_y_offset_eyes

        # Optional 3D cheeks during HAPPY / DANCING
        if mode in (PetMode.HAPPY, PetMode.DANCING):
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            cheek_radius = r * 0.56
            for side in (-1, 1):
                ca = side * 0.56 + yaw
                cz = math.cos(ca)
                if cz > 0.05:
                    cx = math.sin(ca) * cheek_radius
                    c_col = QColor(palette.cheek)
                    c_col.setAlpha(int(palette.cheek.alpha() * cz))
                    painter.setBrush(c_col)
                    painter.drawEllipse(QPointF(cx, -r * 0.30), r * 0.10 * cz, r * 0.055)
            painter.restore()

        # Depth-sort eyes and beak so the nearer eye and protruding beak layer cleanly in 3/4 and profile views
        render_items: list[tuple[float, str, object]] = []
        for spec in eye_specs:
            render_items.append((spec[0], "eye", spec))
        if beak_visible:
            render_items.append((beak_z + 0.18, "beak", (beak_x, beak_y, beak_z)))
        render_items.sort(key=lambda item: item[0])

        for _z, kind, payload in render_items:
            if kind == "eye":
                ez, side, a, ex, ey, rx, ry = payload  # type: ignore[misc]
                self._draw_single_eye_3d(
                    painter, r, palette, mode, is_blinking, elapsed, ez, side, a, ex, ey, rx, ry
                )
            else:
                bx, by, bz = payload  # type: ignore[misc]
                self._draw_beak_3d(painter, r, bx, by, bz, yaw, palette, mode)

    def _draw_single_eye_3d(
        self,
        painter: QPainter,
        r: float,
        palette: _ChickenPalette,
        mode: PetMode,
        is_blinking: bool,
        elapsed: float,
        ez: float,
        side: int,
        azimuth: float,
        ex: float,
        ey: float,
        rx: float,
        ry: float,
    ) -> None:
        painter.save()
        # Subtle socket ambient occlusion shadow on the plush head
        painter.setPen(Qt.PenStyle.NoPen)
        socket_shade = QColor(palette.rim_shadow)
        socket_shade.setAlpha(int(68 * max(0.2, ez)))
        painter.setBrush(socket_shade)
        painter.drawEllipse(QPointF(ex, ey + r * 0.015), rx * 1.05, ry * 1.03)

        # Spherical 3D white eyeball
        eye_border = QPen(QColor(175, 172, 168, 135), max(0.8, r * 0.018))
        painter.setPen(eye_border)
        grad = QRadialGradient(QPointF(ex - rx * 0.24, ey - ry * 0.26), max(rx, ry) * 1.35)
        grad.setColorAt(0.0, QColor("#FFFFFF"))
        grad.setColorAt(0.72, palette.eye_white)
        grad.setColorAt(1.0, palette.eye_shadow)
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(QPointF(ex, ey), rx, ry)

        if mode == PetMode.HAPPY:
            smile_pen = QPen(
                palette.pupil,
                max(1.7, r * 0.046),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
            painter.setPen(smile_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            arc = QPainterPath()
            arc.moveTo(ex - rx * 0.52, ey + ry * 0.12)
            arc.quadTo(ex, ey - ry * 0.45, ex + rx * 0.52, ey + ry * 0.12)
            painter.drawPath(arc)
        elif is_blinking and mode != PetMode.DRAGGING:
            lid_pen = QPen(
                palette.pupil,
                max(1.5, r * 0.040),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
            painter.setPen(lid_pen)
            arc = QPainterPath()
            arc.moveTo(ex - rx * 0.55, ey + ry * 0.05)
            arc.quadTo(ex, ey + ry * 0.28, ex + rx * 0.55, ey + ry * 0.05)
            painter.drawPath(arc)
        else:
            # Pupil slides onto the outer curvature of the 3D eyeball as the head turns!
            spec = LOCKED_DUNDUN_APPEARANCE
            painter.setPen(Qt.PenStyle.NoPen)
            pupil_base = r * spec.eye_radius * (spec.pupil_drag_ratio if mode == PetMode.DRAGGING else spec.pupil_ratio)
            pupil_rx = pupil_base * (0.36 + 0.64 * max(0.0, ez))
            pupil_ry = pupil_base

            # Keep classic goofy inward bias in front view, smoothly shifting toward gazing direction when turned
            inward_bias = -side * rx * spec.pupil_inward_bias * max(0.0, ez)
            turn_shift = math.sin(azimuth) * rx * 0.28
            jitter_x = math.sin(elapsed * 16.0) * rx * 0.14 if mode == PetMode.DRAGGING else 0.0
            jitter_y = math.cos(elapsed * 13.0) * ry * 0.10 if mode == PetMode.DRAGGING else 0.0

            px = ex + inward_bias + turn_shift + jitter_x
            py = ey + ry * 0.04 + jitter_y

            painter.setBrush(palette.pupil)
            painter.drawEllipse(QPointF(px, py), pupil_rx, pupil_ry)

            painter.setBrush(QColor(255, 255, 255, 220))
            painter.drawEllipse(
                QPointF(px - pupil_rx * 0.28, py - pupil_ry * 0.30),
                max(0.8, pupil_rx * 0.26),
                max(0.8, pupil_ry * 0.24),
            )
            if mode == PetMode.DANCING:
                painter.drawEllipse(
                    QPointF(px + pupil_rx * 0.25, py + pupil_ry * 0.22),
                    max(0.6, pupil_rx * 0.16),
                    max(0.6, pupil_ry * 0.15),
                )

        painter.restore()

    def _draw_beak_3d(
        self,
        painter: QPainter,
        r: float,
        bx: float,
        by: float,
        bz: float,
        yaw: float,
        palette: _ChickenPalette,
        mode: PetMode,
    ) -> None:
        spec = LOCKED_DUNDUN_APPEARANCE
        painter.save()
        sin_y = math.sin(yaw)
        profile = abs(sin_y)
        bw = r * spec.beak_width
        bh = r * spec.beak_height
        orange_pen = QPen(
            palette.orange_outline,
            max(0.9, r * 0.022),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )

        # Soft shadow cast onto face under beak
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(120, 75, 25, int(46 * max(0.2, bz))))
        painter.drawEllipse(QPointF(bx - sin_y * r * 0.02, by + bh * 0.26), bw * 1.02, bh * 0.88)

        if profile > 0.58:
            # Side-profile 3D protruding conical-round beak sticking out from the face!
            fdir = 1.0 if sin_y >= 0.0 else -1.0
            protrude = bw * (1.25 + 0.35 * profile)
            beak_path = QPainterPath()
            beak_path.moveTo(bx - fdir * bw * 0.45, by - bh * 0.78)
            beak_path.cubicTo(
                bx + fdir * protrude * 0.7, by - bh * 0.72,
                bx + fdir * protrude, by - bh * 0.08,
                bx + fdir * protrude * 0.88, by + bh * 0.35,
            )
            beak_path.cubicTo(
                bx + fdir * protrude * 0.45, by + bh * 0.86,
                bx - fdir * bw * 0.45, by + bh * 0.80,
                bx - fdir * bw * 0.45, by - bh * 0.78,
            )
            beak_path.closeSubpath()

            beak_grad = QRadialGradient(QPointF(bx + fdir * bw * 0.2, by - bh * 0.28), bw * 1.6)
            beak_grad.setColorAt(0.0, palette.orange_light)
            beak_grad.setColorAt(0.65, palette.orange_mid)
            beak_grad.setColorAt(1.0, palette.orange_dark)

            painter.setPen(orange_pen)
            painter.setBrush(QBrush(beak_grad))
            painter.drawPath(beak_path)

            # Side mouth line
            painter.setPen(QPen(QColor("#A84506"), max(1.0, r * 0.024), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(
                QPointF(bx - fdir * bw * 0.10, by + bh * 0.22),
                QPointF(bx + fdir * protrude * 0.68, by + bh * 0.26),
            )
        elif mode in (PetMode.DANCING, PetMode.HAPPY):
            # Cheerful open singing beak
            mouth = QPainterPath()
            mouth.addEllipse(QPointF(bx, by + bh * 0.16), bw * 0.82, bh * 0.82)
            painter.setPen(orange_pen)
            painter.setBrush(QColor("#D9533F"))
            painter.drawPath(mouth)

            upper = QPainterPath()
            upper.moveTo(bx - bw * 0.98, by)
            upper.cubicTo(bx - bw * 0.72, by - bh * 1.05, bx + bw * 0.72, by - bh * 1.05, bx + bw * 0.98, by)
            upper.quadTo(bx, by + bh * 0.22, bx - bw * 0.98, by)
            grad = QLinearGradient(bx, by - bh, bx, by + bh * 0.3)
            grad.setColorAt(0.0, palette.orange_light)
            grad.setColorAt(1.0, palette.orange_mid)
            painter.setBrush(QBrush(grad))
            painter.drawPath(upper)
        else:
            # Front/3-quarter plump spherical plush beak
            beak_grad = QRadialGradient(QPointF(bx - bw * 0.20, by - bh * 0.30), bw * 1.45)
            beak_grad.setColorAt(0.0, palette.orange_light)
            beak_grad.setColorAt(0.65, palette.orange_mid)
            beak_grad.setColorAt(1.0, palette.orange_dark)

            painter.setPen(orange_pen)
            painter.setBrush(QBrush(beak_grad))
            painter.drawEllipse(QPointF(bx, by), bw * (1.0 + 0.08 * profile), bh * 0.96)

            crease_pen = QPen(
                QColor("#A84506"),
                max(1.1, r * 0.026),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
            painter.setPen(crease_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            crease = QPainterPath()
            crease.moveTo(bx - bw * 0.54, by + bh * 0.36)
            crease.quadTo(bx + sin_y * bw * 0.18, by - bh * 0.28, bx + bw * 0.54, by + bh * 0.36)
            painter.drawPath(crease)

        painter.restore()

    def _draw_particles(
        self,
        painter: QPainter,
        center: QPointF,
        size: float,
        state: PetState,
    ) -> None:
        if not state.particles:
            return
        painter.save()
        for p in state.particles:
            alpha = int(255 * p.alpha)
            if alpha <= 2:
                continue
            px = center.x() + p.x * size * 0.85
            py = center.y() + p.y * size * 0.85
            pt_size = max(10, int(round(14.0 * p.size * (0.82 + 0.24 * (size / 120.0)))))
            font = QFont("Segoe UI Symbol", pt_size)
            font.setBold(True)
            painter.setFont(font)
            color = QColor(p.color)
            color.setAlpha(alpha)
            painter.setPen(color)
            symbol = _PARTICLE_SYMBOLS.get(p.kind, "♪")
            painter.drawText(QRectF(px - 20, py - 20, 40, 40), Qt.AlignmentFlag.AlignCenter, symbol)
        painter.restore()

    def _draw_bubble(
        self,
        painter: QPainter,
        canvas_rect: QRectF,
        chicken_center: QPointF,
        chicken_size: float,
        text: str,
        subtext: str,
        is_urgent: bool,
    ) -> None:
        bw, bh = self.measure_bubble_size(text, subtext, is_urgent=is_urgent)
        if bw <= 0 or bh <= 0:
            return

        body_h = bh - self.BUBBLE_TAIL_HEIGHT
        bx = chicken_center.x() - bw / 2.0
        bx = max(canvas_rect.left() + 4.0, min(bx, canvas_rect.right() - bw - 4.0))
        by = chicken_center.y() - chicken_size * 0.56 - bh - 6.0
        by = max(canvas_rect.top() + 4.0, by)

        bubble_rect = QRectF(bx, by, bw, body_h)

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(40, 30, 20, 28))
        painter.drawRoundedRect(bubble_rect.translated(0, 2), 12, 12)

        bg_color = QColor(255, 250, 238, 245) if is_urgent else QColor(255, 255, 255, 242)
        border_color = QColor("#F59E0B") if is_urgent else QColor("#E2D5C3")

        tail_x = max(bx + 16.0, min(chicken_center.x(), bx + bw - 16.0))
        path = QPainterPath()
        path.addRoundedRect(bubble_rect, 12.0, 12.0)

        tail = QPainterPath()
        tail.moveTo(tail_x - 6.0, by + body_h - 1.0)
        tail.lineTo(tail_x, by + body_h + self.BUBBLE_TAIL_HEIGHT)
        tail.lineTo(tail_x + 6.0, by + body_h - 1.0)
        tail.closeSubpath()
        combined = path.united(tail)

        painter.setBrush(bg_color)
        painter.setPen(QPen(border_color, 1.6 if is_urgent else 1.2))
        painter.drawPath(combined)

        main_font, sub_font = self._bubble_fonts(is_urgent)
        main_fm = QFontMetrics(main_font)
        sub_fm = QFontMetrics(sub_font)

        cur_y = by + self.BUBBLE_PAD_Y
        if text:
            painter.setFont(main_font)
            painter.setPen(QColor("#5B3412") if is_urgent else QColor("#3F352C"))
            text_rect = QRectF(bx + self.BUBBLE_PAD_X, cur_y, bw - self.BUBBLE_PAD_X * 2, main_fm.height())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, text)
            cur_y += main_fm.height() + self.BUBBLE_LINE_GAP
        if subtext:
            painter.setFont(sub_font)
            painter.setPen(QColor("#D97706") if is_urgent else QColor("#7A6E62"))
            sub_rect = QRectF(bx + self.BUBBLE_PAD_X, cur_y, bw - self.BUBBLE_PAD_X * 2, sub_fm.height())
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, subtext)

        painter.restore()


def create_chicken_pixmap(size: int = 64, body_color: str = DEFAULT_BODY_COLOR) -> QPixmap:
    dim = max(16, int(size))
    pixmap = QPixmap(dim, dim)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    cfg = PetConfig(body_color=body_color).clamp()
    state = PetState(cfg)
    renderer = DundunChickenRenderer()
    center = QPointF(dim * 0.5, dim * 0.52)
    renderer.draw(
        painter=painter,
        canvas_rect=QRectF(0, 0, dim, dim),
        state=state,
        chicken_size=dim * 0.90,
        chicken_center=center,
        show_bubble=False,
    )
    painter.end()
    return pixmap

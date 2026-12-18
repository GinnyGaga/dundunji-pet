from __future__ import annotations

import math
import random
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QColor,
    QContextMenuEvent,
    QIcon,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
)
from PyQt6.QtWidgets import QApplication, QColorDialog, QMenu, QWidget

from dundun_pet.config import (
    COLOR_PRESETS,
    PetConfig,
    color_preset_name,
    normalize_hex_color,
)
from dundun_pet.renderer import DundunChickenRenderer, create_chicken_pixmap
from dundun_pet.settings_dialog import SettingsDialog
from dundun_pet.state import PetMode, PetState

try:
    import winsound
except ImportError:  # pragma: no cover - non-Windows fallback
    winsound = None

_CHIME_LOCK = threading.Lock()
_INTERVAL_PRESETS = [1, 15, 30, 45, 60, 90]


def _play_gentle_chime_async() -> None:
    if not _CHIME_LOCK.acquire(blocking=False):
        return

    def _worker() -> None:
        try:
            if winsound is not None:
                for freq, dur in ((523, 95), (659, 95), (784, 150)):
                    winsound.Beep(freq, dur)
                    time.sleep(0.03)
        except Exception:
            pass
        finally:
            _CHIME_LOCK.release()

    thread = threading.Thread(target=_worker, name="dundun-chime", daemon=True)
    thread.start()


def _create_color_swatch_icon(hex_color: str, size: int = 16) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(hex_color))
    painter.setPen(QColor("#8C7A6B"))
    painter.drawEllipse(1, 1, size - 2, size - 2)
    painter.end()
    return QIcon(pix)


class DundunPetWindow(QWidget):
    quit_requested = pyqtSignal()
    restart_requested = pyqtSignal()
    appearance_changed = pyqtSignal()

    def __init__(
        self,
        config: PetConfig,
        interval_override: Optional[int] = None,
        config_path: Path | str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config_path: Optional[Path] = Path(config_path) if config_path is not None else None
        base_cfg = replace(config).clamp()
        self._persisted_interval = base_cfg.reminder_interval_minutes
        self._has_interval_override = False

        runtime_cfg = replace(base_cfg)
        if interval_override is not None:
            runtime_cfg.reminder_interval_minutes = max(1, min(240, int(interval_override)))
            self._has_interval_override = True

        self.config: PetConfig = runtime_cfg.clamp()
        self.state: PetState = PetState(self.config)
        self.renderer: DundunChickenRenderer = DundunChickenRenderer()

        # Logical center of the chicken in global screen coordinates
        self._anchor_x: float = 0.0
        self._anchor_y: float = 0.0
        self._local_cx: float = 64.0
        self._local_cy: float = 64.0

        # Free-roam & return-home state for dance reminders
        self._home_x: float = 0.0
        self._home_y: float = 0.0
        self._roam_vx: float = 0.0
        self._roam_vy: float = 0.0
        self._roam_turn_timer: float = 0.0
        self._returning_home: bool = False

        # Pointer / drag state
        self._mouse_pressed: bool = False
        self._is_dragging: bool = False
        self._press_global: QPointF = QPointF()
        self._drag_grab_offset: QPointF = QPointF()
        self._last_drag_global_x: float = 0.0

        # Keep one owned menu alive across native Windows mouse events.
        self._context_menu = QMenu(self)

        self._setup_window_flags()
        self._init_initial_position()
        self._sync_geometry(clamp_to_screen=True)
        # Re-sync logical anchor with clamped initial window placement so first drag never jumps
        self._anchor_x = float(self.x()) + self._local_cx
        self._anchor_y = float(self.y()) + self._local_cy
        self._home_x = self._anchor_x
        self._home_y = self._anchor_y

        self._last_tick = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    def _setup_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def _current_screen_geometry(self) -> QRect:
        screen = QApplication.screenAt(QPointF(self._anchor_x, self._anchor_y).toPoint())
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1280, 720)
        return screen.availableGeometry()

    def _init_initial_position(self) -> None:
        primary = QApplication.primaryScreen()
        avail = primary.availableGeometry() if primary is not None else QRect(0, 0, 1280, 720)
        if self.config.last_x is not None and self.config.last_y is not None:
            self._anchor_x = float(self.config.last_x)
            self._anchor_y = float(self.config.last_y)
        else:
            margin = max(90, int(self.config.base_size * 0.9))
            self._anchor_x = float(avail.right() - margin)
            self._anchor_y = float(avail.bottom() - margin)

    def _compute_canvas_layout(self) -> tuple[int, int, float, float, float]:
        chicken_size = float(self.config.base_size) * self.state.current_scale
        base_w = max(124, int(math.ceil(chicken_size * 1.48)))

        has_bubble = self.config.show_bubble and bool(self.state.bubble_text or self.state.bubble_subtext)
        if has_bubble:
            bw, bh = DundunChickenRenderer.measure_bubble_size(
                self.state.bubble_text,
                self.state.bubble_subtext,
                is_urgent=(self.state.mode == PetMode.DANCING),
            )
            canvas_w = max(base_w, int(math.ceil(bw)) + 24)
            top_pad = int(math.ceil(bh)) + 20
        else:
            canvas_w = base_w
            top_pad = int(math.ceil(chicken_size * 0.28))

        local_cx = canvas_w / 2.0
        local_cy = float(top_pad) + chicken_size * 0.56
        canvas_h = int(math.ceil(local_cy + chicken_size * 0.56))
        return canvas_w, canvas_h, local_cx, local_cy, chicken_size

    def _sync_geometry(self, clamp_to_screen: bool = True) -> None:
        canvas_w, canvas_h, local_cx, local_cy, _ = self._compute_canvas_layout()
        self._local_cx = local_cx
        self._local_cy = local_cy

        wx = int(round(self._anchor_x - local_cx))
        wy = int(round(self._anchor_y - local_cy))

        if clamp_to_screen:
            avail = self._current_screen_geometry()
            max_x = max(avail.left(), avail.right() - canvas_w + 1)
            max_y = max(avail.top(), avail.bottom() - canvas_h + 1)
            wx = max(avail.left(), min(wx, max_x))
            wy = max(avail.top(), min(wy, max_y))

        if self.x() != wx or self.y() != wy or self.width() != canvas_w or self.height() != canvas_h:
            self.setGeometry(wx, wy, canvas_w, canvas_h)

    def _init_roam_velocity(self) -> None:
        avail = self._current_screen_geometry()
        center_x = avail.left() + avail.width() * 0.5
        center_y = avail.top() + avail.height() * 0.5
        base_angle = math.atan2(center_y - self._anchor_y, center_x - self._anchor_x)
        angle = base_angle + random.uniform(-0.75, 0.75)
        speed = random.uniform(155.0, 210.0)
        self._roam_vx = math.cos(angle) * speed
        self._roam_vy = math.sin(angle) * speed
        self._roam_turn_timer = random.uniform(1.4, 2.4)

    def _step_roam_or_return(self, dt: float) -> None:
        dt = max(0.0, min(float(dt), 0.25))
        if self._is_dragging or self.state.mode == PetMode.DRAGGING:
            return

        if self.state.mode == PetMode.DANCING:
            avail = self._current_screen_geometry()
            canvas_w, canvas_h, local_cx, local_cy, _ = self._compute_canvas_layout()

            if math.hypot(self._roam_vx, self._roam_vy) < 40.0:
                self._init_roam_velocity()

            self._roam_turn_timer -= dt
            if self._roam_turn_timer <= 0.0:
                angle = math.atan2(self._roam_vy, self._roam_vx) + random.uniform(-0.85, 0.85)
                speed = random.uniform(150.0, 215.0)
                self._roam_vx = math.cos(angle) * speed
                self._roam_vy = math.sin(angle) * speed
                self._roam_turn_timer = random.uniform(1.2, 2.5)

            self._anchor_x += self._roam_vx * dt
            self._anchor_y += self._roam_vy * dt

            min_ax = float(avail.left()) + local_cx
            max_ax = max(min_ax, float(avail.right() + 1) - (canvas_w - local_cx))
            min_ay = float(avail.top()) + local_cy
            max_ay = max(min_ay, float(avail.bottom() + 1) - (canvas_h - local_cy))

            if self._anchor_x < min_ax:
                self._anchor_x = min_ax
                self._roam_vx = abs(self._roam_vx)
            elif self._anchor_x > max_ax:
                self._anchor_x = max_ax
                self._roam_vx = -abs(self._roam_vx)

            if self._anchor_y < min_ay:
                self._anchor_y = min_ay
                self._roam_vy = abs(self._roam_vy)
            elif self._anchor_y > max_ay:
                self._anchor_y = max_ay
                self._roam_vy = -abs(self._roam_vy)

        elif self._returning_home:
            dx = self._home_x - self._anchor_x
            dy = self._home_y - self._anchor_y
            dist = math.hypot(dx, dy)
            if dist <= 1.5:
                self._anchor_x = self._home_x
                self._anchor_y = self._home_y
                self._returning_home = False
                return

            exp_step = dist * (1.0 - math.exp(-5.5 * dt))
            min_step = 220.0 * dt
            step = max(exp_step, min_step)
            if step >= dist:
                self._anchor_x = self._home_x
                self._anchor_y = self._home_y
                self._returning_home = False
            else:
                ratio = step / dist
                self._anchor_x += dx * ratio
                self._anchor_y += dy * ratio

    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now

        triggered = self.state.step(dt)
        if triggered:
            self._on_reminder_triggered()

        self._step_roam_or_return(dt)
        self._sync_geometry(clamp_to_screen=not self._is_dragging)
        self.update()

    def _on_reminder_triggered(self) -> None:
        self._home_x = self._anchor_x
        self._home_y = self._anchor_y
        self._returning_home = False
        self._init_roam_velocity()
        if self.config.sound_enabled:
            _play_gentle_chime_async()
        self.show_and_raise()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        chicken_size = float(self.config.base_size) * self.state.current_scale
        self.renderer.draw(
            painter=painter,
            canvas_rect=QRectF(self.rect()),
            state=self.state,
            chicken_size=chicken_size,
            chicken_center=QPointF(self._local_cx, self._local_cy),
            show_bubble=self.config.show_bubble,
        )
        painter.end()

    def _finish_drag(self) -> None:
        was_dragging = self._is_dragging or self.state.mode == PetMode.DRAGGING
        self._mouse_pressed = False
        self._is_dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if was_dragging:
            self.state.end_drag()
            self._home_x = self._anchor_x
            self._home_y = self._anchor_y
            self._persist_anchor_position()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            global_pos = event.globalPosition()
            self._mouse_pressed = True
            self._is_dragging = False
            self._press_global = global_pos
            self._last_drag_global_x = global_pos.x()
            self._drag_grab_offset = QPointF(global_pos.x() - self.x(), global_pos.y() - self.y())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            if self._mouse_pressed or self._is_dragging or self.state.mode == PetMode.DRAGGING:
                self._finish_drag()
            super().mouseMoveEvent(event)
            return

        if self._mouse_pressed:
            global_pos = event.globalPosition()
            if not self._is_dragging:
                delta = global_pos - self._press_global
                if math.hypot(delta.x(), delta.y()) >= 3.0:
                    self._is_dragging = True
                    self._returning_home = False
                    self.state.begin_drag()

            if self._is_dragging:
                new_wx = global_pos.x() - self._drag_grab_offset.x()
                new_wy = global_pos.y() - self._drag_grab_offset.y()
                dx = global_pos.x() - self._last_drag_global_x
                self._last_drag_global_x = global_pos.x()
                self.state.update_drag_motion(dx)

                self._anchor_x = new_wx + self._local_cx
                self._anchor_y = new_wy + self._local_cy
                self.move(int(round(new_wx)), int(round(new_wy)))
                self.update()
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._mouse_pressed:
            was_dragging = self._is_dragging
            self._finish_drag()
            if not was_dragging:
                if self.state.mode == PetMode.DANCING:
                    self.acknowledge_break()
                else:
                    self.state.poke()
                    self._sync_geometry(clamp_to_screen=True)
                    self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        if not self._context_menu.isVisible():
            self.populate_menu(self._context_menu)
            # Return to Qt's main event loop instead of nesting a loop inside
            # the native context-menu event while startup/paint events run.
            self._context_menu.popup(event.globalPos())
        event.accept()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._context_menu.close()
        self._timer.stop()
        super().closeEvent(event)

    def _save_config_to_disk(self) -> None:
        cfg_to_save = replace(self.config)
        cfg_to_save.last_x = int(round(self._anchor_x))
        cfg_to_save.last_y = int(round(self._anchor_y))
        if self._has_interval_override:
            cfg_to_save.reminder_interval_minutes = self._persisted_interval
        cfg_to_save.save(self._config_path)

    def _persist_anchor_position(self) -> None:
        self.config.last_x = int(round(self._anchor_x))
        self.config.last_y = int(round(self._anchor_y))
        self._save_config_to_disk()

    def trigger_dance_now(self) -> None:
        if self.state.mode != PetMode.DANCING:
            self._home_x = self._anchor_x
            self._home_y = self._anchor_y
            self._init_roam_velocity()
        self._returning_home = False
        self.state.start_dance_reminder()
        if self.config.sound_enabled:
            _play_gentle_chime_async()
        self._sync_geometry(clamp_to_screen=True)
        self.show_and_raise()
        self.update()

    def acknowledge_break(self) -> None:
        self.state.acknowledge_reminder()
        self._returning_home = True
        self._sync_geometry(clamp_to_screen=True)
        self.update()

    def toggle_pause_reminder(self) -> None:
        self.state.reminder_paused = not self.state.reminder_paused
        if self.state.reminder_paused:
            self.state.show_transient_bubble("提醒已暂停，随时可以恢复哦~")
        else:
            self.state.show_transient_bubble(f"提醒已恢复！{self.state.format_remaining_time()} 后提醒休息~")
        self._sync_geometry(clamp_to_screen=True)
        self.update()

    def reset_timer(self) -> None:
        self.state.reset_reminder_timer()
        self.state.show_transient_bubble(f"倒计时已重置为 {self.config.reminder_interval_minutes} 分钟~")
        self._sync_geometry(clamp_to_screen=True)
        self.update()

    def set_interval_minutes(self, minutes: int) -> None:
        clamped = max(1, min(240, int(minutes)))
        self.config.reminder_interval_minutes = clamped
        self._persisted_interval = clamped
        self._has_interval_override = False
        self.state.apply_config(self.config, reset_timer=True)
        self._save_config_to_disk()
        self.state.show_transient_bubble(f"提醒间隔已设为 {clamped} 分钟~")
        self._sync_geometry(clamp_to_screen=True)
        self.update()

    def set_body_color(self, hex_color: str) -> None:
        normalized = normalize_hex_color(hex_color, self.config.body_color)
        self.config.body_color = normalized
        self._save_config_to_disk()

        preset_name = color_preset_name(normalized)
        if preset_name:
            self.state.show_transient_bubble(f"换上「{preset_name}」新羽绒啦，好不好看~")
        else:
            self.state.show_transient_bubble("换上专属新颜色啦，独一无二~")

        app = QApplication.instance()
        if app is not None:
            app.setWindowIcon(QIcon(create_chicken_pixmap(64, normalized)))
        self.appearance_changed.emit()
        self._sync_geometry(clamp_to_screen=True)
        self.update()

    def _pick_custom_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self.config.body_color), self, "自定义墩墩鸡颜色")
        if chosen.isValid():
            self.set_body_color(chosen.name())

    def toggle_always_on_top(self) -> None:
        self.config.always_on_top = not self.config.always_on_top
        was_visible = self.isVisible()
        self._setup_window_flags()
        if was_visible:
            self.show()
            self.raise_()
        self._save_config_to_disk()
        self.state.show_transient_bubble("已开启窗口置顶~" if self.config.always_on_top else "已取消窗口置顶~")
        self._sync_geometry(clamp_to_screen=True)
        self.update()

    def open_settings_dialog(self) -> None:
        dialog = SettingsDialog(self.config, self)
        if dialog.exec():
            new_cfg = dialog.result_config()
            interval_changed = new_cfg.reminder_interval_minutes != self.config.reminder_interval_minutes
            top_changed = new_cfg.always_on_top != self.config.always_on_top
            color_changed = new_cfg.body_color != self.config.body_color

            self.config = new_cfg
            self._persisted_interval = new_cfg.reminder_interval_minutes
            self._has_interval_override = False
            self.state.apply_config(self.config, reset_timer=interval_changed)

            if top_changed:
                was_visible = self.isVisible()
                self._setup_window_flags()
                if was_visible:
                    self.show()
                    self.raise_()

            self._save_config_to_disk()

            if color_changed:
                app = QApplication.instance()
                if app is not None:
                    app.setWindowIcon(QIcon(create_chicken_pixmap(64, self.config.body_color)))
                self.appearance_changed.emit()

            self.state.show_transient_bubble("设置已保存生效~")
            self._sync_geometry(clamp_to_screen=True)
            self.update()

    def show_and_raise(self) -> None:
        if not self.isVisible():
            self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show_and_raise()

    def populate_menu(self, menu: QMenu) -> None:
        menu.clear()
        for child_menu in list(menu.findChildren(QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly)):
            child_menu.setParent(None)
            child_menu.deleteLater()

        if self.state.mode == PetMode.DANCING:
            status_text = "💃 正在跳舞提醒休息！"
        elif self.state.reminder_paused:
            status_text = f"⏸ 提醒已暂停（剩余 {self.state.format_remaining_time()}）"
        else:
            status_text = f"⏳ 距离下次休息：{self.state.format_remaining_time()}"
        status_act = QAction(status_text, menu)
        status_act.setEnabled(False)
        menu.addAction(status_act)
        menu.addSeparator()

        if self.state.mode == PetMode.DANCING:
            ack_act = QAction("✅ 我去休息啦（结束跳舞）", menu)
            ack_act.triggered.connect(self.acknowledge_break)
            menu.addAction(ack_act)
        else:
            dance_act = QAction("💃 立即跳舞变大（测试提醒）", menu)
            dance_act.triggered.connect(self.trigger_dance_now)
            menu.addAction(dance_act)

        color_menu = QMenu("🎨 更换小鸡颜色", menu)
        for name, hex_code in COLOR_PRESETS:
            act = QAction(_create_color_swatch_icon(hex_code), name, color_menu)
            act.setCheckable(True)
            act.setChecked(self.config.body_color.upper() == hex_code.upper())
            act.triggered.connect(lambda _checked=False, code=hex_code: self.set_body_color(code))
            color_menu.addAction(act)
        color_menu.addSeparator()
        custom_act = QAction("自定义颜色…", color_menu)
        custom_act.triggered.connect(self._pick_custom_color)
        color_menu.addAction(custom_act)
        menu.addMenu(color_menu)

        interval_menu = QMenu("⏰ 提醒间隔", menu)
        for mins in _INTERVAL_PRESETS:
            act = QAction(f"{mins} 分钟", interval_menu)
            act.setCheckable(True)
            act.setChecked(self.config.reminder_interval_minutes == mins)
            act.triggered.connect(lambda _checked=False, m=mins: self.set_interval_minutes(m))
            interval_menu.addAction(act)
        menu.addMenu(interval_menu)

        menu.addSeparator()

        pause_act = QAction("▶ 恢复提醒" if self.state.reminder_paused else "⏸ 暂停提醒", menu)
        pause_act.triggered.connect(self.toggle_pause_reminder)
        menu.addAction(pause_act)

        reset_act = QAction("🔄 重置倒计时", menu)
        reset_act.triggered.connect(self.reset_timer)
        menu.addAction(reset_act)

        top_act = QAction("📌 窗口始终置顶", menu)
        top_act.setCheckable(True)
        top_act.setChecked(self.config.always_on_top)
        top_act.triggered.connect(self.toggle_always_on_top)
        menu.addAction(top_act)

        vis_act = QAction("🙈 隐藏到托盘" if self.isVisible() else "🐣 显示墩墩鸡", menu)
        vis_act.triggered.connect(self.toggle_visibility)
        menu.addAction(vis_act)

        settings_act = QAction("⚙ 详细设置…", menu)
        settings_act.triggered.connect(self.open_settings_dialog)
        menu.addAction(settings_act)

        menu.addSeparator()

        restart_act = QAction("🔁 重启墩墩鸡", menu)
        restart_act.triggered.connect(self.restart_requested.emit)
        menu.addAction(restart_act)

        quit_act = QAction("👋 退出墩墩鸡", menu)
        quit_act.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_act)

from __future__ import annotations

import dataclasses
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PyQt6.QtCore import QEvent, QEventLoop, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QContextMenuEvent, QFont, QFontMetrics, QMouseEvent, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu

from dundun_pet.config import COLOR_PRESETS, DEFAULT_BODY_COLOR, PetConfig, _default_config_path
from dundun_pet.paths import app_data_dir
from dundun_pet.pet_window import DundunPetWindow, _CHIME_LOCK, _play_gentle_chime_async
from dundun_pet.renderer import (
    LOCKED_DUNDUN_APPEARANCE,
    DundunChickenRenderer,
    create_chicken_pixmap,
)
from dundun_pet.settings_dialog import SettingsDialog
from dundun_pet.state import PetMode, PetState
from dundun_pet.tray import DundunTrayIcon
from main import (
    _build_restart_command,
    _handle_qt_exception,
    _notify_existing_instance,
    _spawn_restart_process,
    _start_single_instance_server,
)


class DundunPetTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_frozen_config_persists_outside_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(sys, "frozen", True, create=True), patch.dict(os.environ, {"APPDATA": tmp}):
                expected_dir = Path(tmp) / "DundunChicken"
                self.assertEqual(app_data_dir(), expected_dir)
                self.assertEqual(_default_config_path(), expected_dir / "pet_config.json")
                PetConfig(body_color="#FFC8D9", reminder_interval_minutes=30).save()
                restored = PetConfig.load()
                self.assertEqual(restored.body_color, "#FFC8D9")
                self.assertEqual(restored.reminder_interval_minutes, 30)

    def test_frozen_restart_launches_independent_executable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executable = str(Path(tmp) / "DundunChicken.exe")
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "executable", executable),
                patch("main.subprocess.Popen") as popen,
            ):
                cmd = _build_restart_command(["--demo-dance", "--interval", "15"])
                self.assertEqual(cmd, [executable, "--interval", "15"])
                _spawn_restart_process(cmd)
                popen.assert_called_once()
                self.assertEqual(popen.call_args.args[0], cmd)
                self.assertEqual(Path(popen.call_args.kwargs["cwd"]), Path(tmp).resolve())
                self.assertEqual(popen.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")

    def test_gui_callback_exception_is_logged_without_console(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch("main.app_data_dir", return_value=Path(tmp)),
                patch.object(sys, "platform", "test"),
                patch.object(sys, "stderr", None),
                patch("main.QApplication.instance") as instance,
            ):
                try:
                    raise RuntimeError("context menu callback failed")
                except RuntimeError:
                    _handle_qt_exception(*sys.exc_info())
                detail = (Path(tmp) / "startup_error.log").read_text(encoding="utf-8")
                self.assertIn("RuntimeError: context menu callback failed", detail)
                self.assertIn("Traceback", detail)
                instance.return_value.exit.assert_called_once_with(1)

    def _mouse_event(
        self,
        ev_type: QEvent.Type,
        global_x: float,
        global_y: float,
        button: Qt.MouseButton = Qt.MouseButton.LeftButton,
        buttons: Qt.MouseButton = Qt.MouseButton.LeftButton,
    ) -> QMouseEvent:
        return QMouseEvent(
            ev_type,
            QPointF(40, 40),
            QPointF(global_x, global_y),
            button,
            buttons,
            Qt.KeyboardModifier.NoModifier,
        )

    def test_config_sanitizes_invalid_types_and_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "reminder_interval_minutes": 999,
                        "base_size": 10,
                        "dance_scale": 5.5,
                        "body_color": "not-a-hex",
                        "last_x": "not_a_number",
                        "last_y": True,
                    }
                ),
                encoding="utf-8",
            )
            cfg = PetConfig.load(cfg_path)
            self.assertEqual(cfg.reminder_interval_minutes, 240)
            self.assertEqual(cfg.base_size, 84)
            self.assertEqual(cfg.dance_scale, 4.0)
            self.assertEqual(cfg.body_color, DEFAULT_BODY_COLOR)
            self.assertIsNone(cfg.last_x)
            self.assertIsNone(cfg.last_y)

            # Should construct window cleanly without crashing
            w = DundunPetWindow(cfg, config_path=cfg_path)
            w.close()

    def test_drag_after_offscreen_restore_does_not_jump(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            cfg = PetConfig(last_x=99999, last_y=99999)
            w = DundunPetWindow(cfg, config_path=cfg_path)
            x0, y0 = w.x(), w.y()

            w.mousePressEvent(self._mouse_event(QEvent.Type.MouseButtonPress, x0 + 40, y0 + 40))
            w.mouseMoveEvent(self._mouse_event(QEvent.Type.MouseMove, x0 + 30, y0 + 40))
            self.assertLessEqual(abs(w.x() - (x0 - 10)), 2)

            w.mouseReleaseEvent(
                self._mouse_event(
                    QEvent.Type.MouseButtonRelease,
                    x0 + 30,
                    y0 + 40,
                    Qt.MouseButton.LeftButton,
                    Qt.MouseButton.NoButton,
                )
            )
            w.close()

    def test_drag_while_enlarged_at_corner_does_not_jump(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            avail = QApplication.primaryScreen().availableGeometry()
            cfg = PetConfig(
                base_size=132,
                dance_scale=2.2,
                sound_enabled=False,
                last_x=avail.right() - 40,
                last_y=avail.bottom() - 20,
            )
            w = DundunPetWindow(cfg, config_path=cfg_path)
            w.trigger_dance_now()
            for _ in range(100):
                w.state.step(1 / 60)
            w._sync_geometry(clamp_to_screen=True)
            x0, y0 = w.x(), w.y()

            w.mousePressEvent(self._mouse_event(QEvent.Type.MouseButtonPress, x0 + 40, y0 + 40))
            w.mouseMoveEvent(self._mouse_event(QEvent.Type.MouseMove, x0 + 30, y0 + 40))
            self.assertLessEqual(abs(w.x() - (x0 - 10)), 2)
            w.close()

    def test_lost_mouse_release_recovers_from_dragging_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            w = DundunPetWindow(PetConfig(sound_enabled=False), config_path=cfg_path)
            w.mousePressEvent(self._mouse_event(QEvent.Type.MouseButtonPress, 200, 200))
            w.mouseMoveEvent(self._mouse_event(QEvent.Type.MouseMove, 220, 200))
            self.assertEqual(w.state.mode, PetMode.DRAGGING)

            # Move with NoButton (mouseRelease swallowed by OS)
            w.mouseMoveEvent(
                self._mouse_event(
                    QEvent.Type.MouseMove,
                    225,
                    200,
                    Qt.MouseButton.NoButton,
                    Qt.MouseButton.NoButton,
                )
            )
            self.assertEqual(w.state.mode, PetMode.IDLE)
            w.close()

    def test_dancing_reminder_bubble_preserves_ack_hint_on_menu_actions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            w = DundunPetWindow(PetConfig(sound_enabled=False), config_path=cfg_path)
            w.trigger_dance_now()

            w.toggle_pause_reminder()
            self.assertEqual(w.state.mode, PetMode.DANCING)
            self.assertIn("点击墩墩鸡", w.state.bubble_subtext)

            w.reset_timer()
            self.assertIn("点击墩墩鸡", w.state.bubble_subtext)

            w.set_interval_minutes(30)
            self.assertIn("点击墩墩鸡", w.state.bubble_subtext)
            w.close()

    def test_populate_menu_does_not_leak_submenus(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            w = DundunPetWindow(PetConfig(sound_enabled=False), config_path=cfg_path)
            menu = QMenu()
            for _ in range(12):
                w.populate_menu(menu)
            self.assertEqual(len(menu.findChildren(QMenu)), 2)
            w.close()

    def test_context_menu_opens_after_startup_and_reuses_owned_menu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            w = DundunPetWindow(PetConfig(sound_enabled=False), config_path=Path(tmp) / "pet_config.json")
            w.show()
            errors = []
            opened = []
            try:
                with patch.object(sys, "excepthook", lambda *exc: errors.append(exc)):
                    for _ in range(3):
                        loop = QEventLoop()

                        def dismiss_menu():
                            popup = QApplication.activePopupWidget()
                            if isinstance(popup, QMenu):
                                opened.append(popup)
                                popup.close()
                            loop.quit()

                        QTimer.singleShot(20, dismiss_menu)
                        pos = w.rect().center()
                        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, w.mapToGlobal(pos))
                        QApplication.postEvent(w, event)
                        loop.exec()
                        self.assertTrue(w.isVisible())
                        self.assertTrue(w._timer.isActive())
                self.assertEqual(errors, [])
                self.assertEqual(len(opened), 3)
                self.assertEqual(len(w.findChildren(QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly)), 1)
            finally:
                w.close()

    def test_canvas_expands_for_long_speech_bubble_without_clipping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            w = DundunPetWindow(PetConfig(base_size=84, show_bubble=True, sound_enabled=False), config_path=cfg_path)
            w.state.bubble_text = "提醒已恢复！44:59 后提醒休息，记得喝水活动肩颈哦~"
            w._sync_geometry(clamp_to_screen=True)

            bw, _ = DundunChickenRenderer.measure_bubble_size(w.state.bubble_text, "", is_urgent=False)
            self.assertGreaterEqual(w.width(), int(bw + 16))
            w.close()

    def test_cli_interval_override_not_persisted_on_drag_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            original = PetConfig(reminder_interval_minutes=45, sound_enabled=False)
            original.save(cfg_path)

            loaded = PetConfig.load(cfg_path)
            w = DundunPetWindow(loaded, interval_override=1, config_path=cfg_path)
            self.assertEqual(w.config.reminder_interval_minutes, 1)

            # Saving anchor position after drag should keep 45 minutes on disk
            w._persist_anchor_position()
            reloaded = PetConfig.load(cfg_path)
            self.assertEqual(reloaded.reminder_interval_minutes, 45)

            # Explicitly changing interval from UI SHOULD persist the new value
            w.set_interval_minutes(30)
            reloaded2 = PetConfig.load(cfg_path)
            self.assertEqual(reloaded2.reminder_interval_minutes, 30)
            w.close()

    def test_dance_particles_never_exceed_max_life(self) -> None:
        st = PetState(PetConfig())
        for _ in range(300):
            st._spawn_dance_particle()
        for p in st.particles:
            self.assertLessEqual(p.life, p.max_life)
            self.assertGreater(p.max_life, 0.0)

    def test_settings_dialog_stays_on_top_and_returns_clamped_config(self) -> None:
        dlg = SettingsDialog(PetConfig(reminder_interval_minutes=45, dance_scale=2.0))
        self.assertTrue(bool(dlg.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
        # Simulate user typing a higher scale directly without blurring before saving
        dlg.scale_spin.lineEdit().setText("3.2 倍")
        cfg = dlg.result_config()
        self.assertEqual(cfg.reminder_interval_minutes, 45)
        self.assertAlmostEqual(cfg.dance_scale, 3.2, places=2)
        dlg.close()

    def test_changing_dance_scale_updates_dancing_size_immediately(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            w = DundunPetWindow(PetConfig(base_size=120, dance_scale=1.5, sound_enabled=False), config_path=cfg_path)
            w.trigger_dance_now()
            for _ in range(120):
                w.state.step(1 / 60)
                w._sync_geometry(True)
            width_small = w.width()

            # Update dance_scale to 3.2 while dancing -> should grow substantially
            new_cfg = PetConfig(base_size=120, dance_scale=3.2, sound_enabled=False)
            w.config = new_cfg
            w.state.apply_config(new_cfg, reset_timer=False)
            for _ in range(120):
                w.state.step(1 / 60)
                w._sync_geometry(True)
            self.assertGreater(w.state.current_scale, 3.0)
            self.assertGreater(w.width(), width_small + 150)
            w.close()

    def test_single_instance_ipc_server(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            w = DundunPetWindow(PetConfig(sound_enabled=False), config_path=cfg_path)
            server_name = "DundunChickenTest_SingleInstance_IPC"
            server = _start_single_instance_server(server_name, w)
            self.assertIsNotNone(server)
            try:
                notified = _notify_existing_instance(server_name, demo_dance=True)
                self.assertTrue(notified)
                self.app.processEvents()
            finally:
                if server is not None:
                    server.close()
                w.close()

    def test_state_machine_full_reminder_cycle_and_icon(self) -> None:
        st = PetState(PetConfig(reminder_interval_minutes=1, dance_scale=1.9))
        triggered = sum(1 for _ in range(605) if st.step(0.1))
        self.assertEqual(triggered, 1)
        self.assertEqual(st.mode, PetMode.DANCING)

        for _ in range(90):
            st.step(1 / 60)
        self.assertGreater(st.current_scale, 1.75)

        st.acknowledge_reminder()
        self.assertEqual(st.mode, PetMode.HAPPY)
        self.assertEqual(st.remaining_seconds, 60.0)

        for _ in range(180):
            st.step(1 / 60)
        self.assertEqual(st.mode, PetMode.IDLE)
        self.assertAlmostEqual(st.current_scale, 1.0, delta=0.05)

        pix = create_chicken_pixmap(64)
        self.assertFalse(pix.isNull())

    def test_dancing_roams_freely_across_desktop_and_returns_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            avail = QApplication.primaryScreen().availableGeometry()
            w = DundunPetWindow(PetConfig(sound_enabled=False), config_path=cfg_path)
            home_x, home_y = w._anchor_x, w._anchor_y

            w.trigger_dance_now()
            # Simulate 2.5 seconds of free-roam dancing
            for _ in range(150):
                w.state.step(1 / 60)
                w._step_roam_or_return(1 / 60)
                w._sync_geometry(clamp_to_screen=True)

            # Should have moved noticeably away from its starting spot while staying on screen
            moved_dist = ((w._anchor_x - home_x) ** 2 + (w._anchor_y - home_y) ** 2) ** 0.5
            self.assertGreater(moved_dist, 80.0)
            self.assertGreaterEqual(w.x(), avail.left())
            self.assertGreaterEqual(w.y(), avail.top())
            self.assertLessEqual(w.x() + w.width(), avail.right() + 1)
            self.assertLessEqual(w.y() + w.height(), avail.bottom() + 1)

            # Acknowledge break -> should smoothly glide back home
            w.acknowledge_break()
            self.assertTrue(w._returning_home)
            for _ in range(120):
                w.state.step(1 / 60)
                w._step_roam_or_return(1 / 60)
                w._sync_geometry(clamp_to_screen=True)

            self.assertFalse(w._returning_home)
            self.assertAlmostEqual(w._anchor_x, home_x, delta=3.0)
            self.assertAlmostEqual(w._anchor_y, home_y, delta=3.0)
            w.close()

    def test_dancing_triggers_periodic_spin_and_resets_cleanly(self) -> None:
        st = PetState(PetConfig(dance_scale=1.9))
        st.start_dance_reminder()
        self.assertFalse(st.is_spinning)

        saw_spin = False
        saw_finish = False
        for _ in range(300):  # 5 seconds at 60fps
            st.step(1 / 60)
            if st.is_spinning:
                saw_spin = True
            elif saw_spin:
                saw_finish = True
                break

        self.assertTrue(saw_spin, "Expected dancing chicken to spin periodically")
        self.assertTrue(saw_finish, "Expected spin to finish and reset cleanly")

        # Leaving dance mode must reset any active spin
        st.is_spinning = True
        st.spin_progress = 0.5
        st.acknowledge_reminder()
        self.assertFalse(st.is_spinning)
        self.assertEqual(st.spin_progress, 0.0)

    def test_chime_lock_prevents_reentrant_overlap(self) -> None:
        # Hold lock to ensure _play_gentle_chime_async returns immediately without blocking
        self.assertTrue(_CHIME_LOCK.acquire(blocking=False))
        try:
            _play_gentle_chime_async()
        finally:
            _CHIME_LOCK.release()

    def test_body_color_customization_persists_and_updates_ui(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            original = PetConfig(reminder_interval_minutes=45, sound_enabled=False)
            original.save(cfg_path)

            w = DundunPetWindow(PetConfig.load(cfg_path), interval_override=1, config_path=cfg_path)
            tray = DundunTrayIcon(w)

            # Switch to a preset color
            w.set_body_color("#ffc8d9")
            self.assertEqual(w.config.body_color, "#FFC8D9")
            self.assertIn("樱花粉", w.state.bubble_text)
            self.assertEqual(tray._last_icon_color, "#FFC8D9")

            # Disk persistence must save new color while preserving original 45-min interval
            reloaded = PetConfig.load(cfg_path)
            self.assertEqual(reloaded.body_color, "#FFC8D9")
            self.assertEqual(reloaded.reminder_interval_minutes, 45)

            # Switch to a custom non-preset color
            w.set_body_color("#12ab34")
            self.assertEqual(w.config.body_color, "#12AB34")
            self.assertIn("专属新颜色", w.state.bubble_text)

            # Settings dialog color selection returns chosen color
            dlg = SettingsDialog(w.config)
            dlg.select_color("#BBE3FF")
            res_cfg = dlg.result_config()
            self.assertEqual(res_cfg.body_color, "#BBE3FF")
            dlg.close()

            # Rendered pixmaps across presets are valid and visually distinct
            pix_yellow = create_chicken_pixmap(64, "#FFF29C").toImage()
            pix_pink = create_chicken_pixmap(64, "#FFC8D9").toImage()
            self.assertFalse(pix_yellow.isNull())
            self.assertFalse(pix_pink.isNull())
            # Center belly pixel should differ noticeably between yellow and pink
            self.assertNotEqual(pix_yellow.pixelColor(32, 38), pix_pink.pixelColor(32, 38))

            for _name, hex_code in COLOR_PRESETS:
                self.assertFalse(create_chicken_pixmap(48, hex_code).isNull())

            tray.hide()
            w.close()

    def test_locked_chicken_appearance_and_3d_spin_invariants(self) -> None:
        # Canonical appearance spec must remain immutable and locked
        self.assertEqual(LOCKED_DUNDUN_APPEARANCE.version, "plush-3d-v2")
        self.assertTrue(LOCKED_DUNDUN_APPEARANCE.volumetric_3d_spin)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            LOCKED_DUNDUN_APPEARANCE.eye_radius = 0.2  # type: ignore[misc]

        renderer = DundunChickenRenderer()
        state = PetState(PetConfig(body_color="#FFF29C"))

        def _render_at_yaw(yaw_rad: float):
            pix = QPixmap(200, 200)
            pix.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pix)
            renderer.draw(
                painter=painter,
                canvas_rect=QRectF(0, 0, 200, 200),
                state=state,
                chicken_size=150.0,
                chicken_center=QPointF(100.0, 105.0),
                show_bubble=False,
                yaw_override=yaw_rad,
            )
            painter.end()
            return pix.toImage()

        def _opaque_span_at_row(img, y: int) -> int:
            xs = [x for x in range(img.width()) if img.pixelColor(x, y).alpha() > 200]
            return (max(xs) - min(xs)) if xs else 0

        img_front = _render_at_yaw(0.0)
        img_side = _render_at_yaw(math.pi * 0.5)
        img_back = _render_at_yaw(math.pi)

        # 3D volumetric spin guarantee: 90-degree side profile keeps full plump belly width
        # Sample lower belly row (y=138) below the outstretched wings so we measure body volume directly
        front_width = _opaque_span_at_row(img_front, 138)
        side_width = _opaque_span_at_row(img_side, 138)
        self.assertGreater(front_width, 85)
        self.assertGreaterEqual(side_width, int(front_width * 0.90))

        # Front view shows dark pupils & bright white eyeballs in upper center; back view hides them
        def _has_dark_pupil(img) -> bool:
            return any(
                img.pixelColor(x, y).alpha() > 200
                and img.pixelColor(x, y).red() < 60
                and img.pixelColor(x, y).green() < 60
                and img.pixelColor(x, y).blue() < 60
                for y in range(66, 88)
                for x in range(84, 116)
            )

        self.assertTrue(_has_dark_pupil(img_front))
        self.assertFalse(_has_dark_pupil(img_back))

    def test_context_menu_includes_restart_action_and_builds_restart_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "pet_config.json"
            w = DundunPetWindow(PetConfig(sound_enabled=False), config_path=cfg_path)
            menu = QMenu()
            w.populate_menu(menu)

            restart_actions = [act for act in menu.actions() if "重启墩墩鸡" in act.text()]
            self.assertEqual(len(restart_actions), 1)
            self.assertEqual(len(menu.findChildren(QMenu)), 2)

            triggered = []
            w.restart_requested.connect(lambda: triggered.append(True))
            restart_actions[0].trigger()
            self.assertEqual(triggered, [True])

            cmd = _build_restart_command(["--demo-dance", "--interval", "15", "--allow-multiple"])
            self.assertEqual(cmd[0], sys.executable)
            self.assertTrue(cmd[1].endswith("main.py"))
            self.assertNotIn("--demo-dance", cmd)
            self.assertEqual(cmd[2:], ["--interval", "15", "--allow-multiple"])
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)

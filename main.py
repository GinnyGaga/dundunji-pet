from __future__ import annotations

import argparse
import os
import subprocess
import sys
import traceback
from pathlib import Path
from types import TracebackType
from typing import Optional

from dundun_pet.paths import app_data_dir

try:
    from PyQt6.QtGui import QIcon
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

    from dundun_pet.config import PetConfig
    from dundun_pet.pet_window import DundunPetWindow
    from dundun_pet.renderer import create_chicken_pixmap
    from dundun_pet.tray import DundunTrayIcon
except Exception as _import_exc:  # pragma: no cover - surfaced for pythonw users
    if __name__ == "__main__":
        _detail = traceback.format_exc()
        try:
            _log_path = app_data_dir() / "startup_error.log"
            _log_path.write_text(_detail, encoding="utf-8")
        except OSError:
            pass
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    None,
                    f"墩墩鸡启动失败，缺少依赖或模块异常：\n{_import_exc}\n\n"
                    "请查看 startup_error.log（EXE 版位于 %APPDATA%\\DundunChicken）。",
                    "墩墩鸡启动失败",
                    0x10,
                )
            except Exception:
                pass
        raise
    raise

SINGLE_INSTANCE_SERVER_NAME = "DundunChickenDesktopPet_SingleInstance_v1"


def _handle_qt_exception(
    exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None
) -> None:
    """Qt callbacks bypass the try/except surrounding app.exec()."""
    detail = "".join(traceback.format_exception(exc_type, exc, tb))
    log_location = "startup_error.log"
    try:
        log_path = app_data_dir() / log_location
        log_path.write_text(detail, encoding="utf-8")
        log_location = str(log_path)
    except OSError:
        pass
    if sys.stderr is not None:
        try:
            sys.stderr.write(detail)
        except (OSError, ValueError):
            pass
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None,
                f"墩墩鸡运行时发生错误：\n{exc}\n\n详细日志：{log_location}",
                "墩墩鸡运行错误",
                0x10,
            )
        except Exception:
            pass
    app = QApplication.instance()
    if app is not None:
        app.exit(1)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="黄色墩墩鸡 Windows 桌面小宠物")
    parser.add_argument(
        "--demo-dance",
        action="store_true",
        help="启动后立即进入跳舞变大提醒状态（便于预览效果）",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=None,
        help="临时指定本次运行的提醒间隔（分钟，不会覆盖已保存的配置）",
    )
    parser.add_argument(
        "--allow-multiple",
        action="store_true",
        help="允许同时运行多个墩墩鸡实例",
    )
    return parser.parse_args(argv)


def _notify_existing_instance(server_name: str, demo_dance: bool) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if not socket.waitForConnected(250):
        return False
    cmd = b"DANCE" if demo_dance else b"SHOW"
    socket.write(cmd)
    socket.flush()
    socket.waitForBytesWritten(250)
    socket.disconnectFromServer()
    return True


def _start_single_instance_server(server_name: str, pet: DundunPetWindow) -> Optional[QLocalServer]:
    QLocalServer.removeServer(server_name)
    server = QLocalServer(pet)
    if not server.listen(server_name):
        return None

    def _on_new_connection() -> None:
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            if conn is None:
                continue

            def _handle_read(sock=conn) -> None:
                data = bytes(sock.readAll()).strip()
                if data == b"DANCE":
                    pet.trigger_dance_now()
                else:
                    pet.show_and_raise()
                    pet.state.poke()
                sock.disconnectFromServer()
                sock.deleteLater()

            conn.readyRead.connect(_handle_read)

    server.newConnection.connect(_on_new_connection)
    return server


def _build_restart_command(argv: list[str] | None = None) -> list[str]:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    # Drop --demo-dance on restart so restarting returns to normal idle mode
    filtered = [arg for arg in raw_args if arg != "--demo-dance"]
    if getattr(sys, "frozen", False):
        return [sys.executable, *filtered]
    script_path = Path(__file__).resolve()
    return [sys.executable, str(script_path), *filtered]


def _spawn_restart_process(cmd: list[str]) -> None:
    frozen = getattr(sys, "frozen", False)
    env = os.environ.copy()
    if frozen:
        # A restarted onefile app must unpack its own resources before we exit.
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    subprocess.Popen(
        cmd,
        cwd=str(Path(sys.executable).resolve().parent if frozen else Path(__file__).resolve().parent),
        env=env,
        close_fds=True,
        creationflags=creationflags,
    )


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    args = parse_args(raw_argv)

    app = QApplication(sys.argv)
    app.setApplicationName("黄色墩墩鸡")
    app.setQuitOnLastWindowClosed(False)

    if not args.allow_multiple and _notify_existing_instance(SINGLE_INSTANCE_SERVER_NAME, args.demo_dance):
        return 0

    config = PetConfig.load()
    app.setWindowIcon(QIcon(create_chicken_pixmap(64, config.body_color)))
    pet = DundunPetWindow(config, interval_override=args.interval)

    server = None
    if not args.allow_multiple:
        server = _start_single_instance_server(SINGLE_INSTANCE_SERVER_NAME, pet)

    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = DundunTrayIcon(pet)
        tray.show()

    def _quit() -> None:
        if server is not None:
            server.close()
            QLocalServer.removeServer(SINGLE_INSTANCE_SERVER_NAME)
        if tray is not None:
            tray.hide()
        app.quit()

    def _restart() -> None:
        pet._persist_anchor_position()
        if server is not None:
            server.close()
            QLocalServer.removeServer(SINGLE_INSTANCE_SERVER_NAME)
        if tray is not None:
            tray.hide()
        pet.close()
        _spawn_restart_process(_build_restart_command(raw_argv))
        app.quit()

    pet.quit_requested.connect(_quit)
    pet.restart_requested.connect(_restart)
    pet.show()

    if args.demo_dance:
        pet.trigger_dance_now()

    return app.exec()


if __name__ == "__main__":
    sys.excepthook = _handle_qt_exception
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - prevent silent pythonw exit
        try:
            log_path = app_data_dir() / "startup_error.log"
            log_path.write_text(traceback.format_exc(), encoding="utf-8")
        except OSError:
            pass
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    None,
                    f"墩墩鸡运行时发生错误：\n{exc}\n\n"
                    "请查看 startup_error.log（EXE 版位于 %APPDATA%\\DundunChicken）。",
                    "墩墩鸡启动失败",
                    0x10,
                )
            except Exception:
                pass
        raise SystemExit(1)

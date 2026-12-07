from __future__ import annotations

from PyQt6.QtCore import QObject
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from dundun_pet.pet_window import DundunPetWindow
from dundun_pet.renderer import create_chicken_pixmap


class DundunTrayIcon(QSystemTrayIcon):
    def __init__(self, pet: DundunPetWindow, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.pet = pet
        self._last_icon_color: str = ""
        self._menu = QMenu()
        self._menu.aboutToShow.connect(self._refresh_menu)
        self.setContextMenu(self._menu)
        self.setToolTip("墩墩鸡桌面小宠物")

        self.activated.connect(self._on_activated)
        self.pet.appearance_changed.connect(self.refresh_icon)
        self.refresh_icon()

    def refresh_icon(self) -> None:
        color = self.pet.config.body_color.upper()
        if color == self._last_icon_color:
            return
        self.setIcon(QIcon(create_chicken_pixmap(64, color)))
        self._last_icon_color = color

    def _refresh_menu(self) -> None:
        self.pet.populate_menu(self._menu)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.pet.show_and_raise()
            self.pet.state.poke()

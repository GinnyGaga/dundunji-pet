from __future__ import annotations

from dataclasses import replace

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from dundun_pet.config import (
    COLOR_PRESETS,
    PetConfig,
    color_preset_name,
    normalize_hex_color,
)
from dundun_pet.renderer import create_chicken_pixmap


class SettingsDialog(QDialog):
    def __init__(self, config: PetConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._base_config = replace(config).clamp()
        self._selected_color = self._base_config.body_color

        self.setWindowTitle("墩墩鸡设置")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setWindowIcon(QIcon(create_chicken_pixmap(64, self._selected_color)))
        self.setMinimumWidth(410)

        self._preset_buttons: dict[str, QPushButton] = {}
        self._build_ui()
        self.select_color(self._selected_color)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(12)

        color_group = QGroupBox("小鸡外观配色")
        color_outer = QHBoxLayout(color_group)

        preview_col = QVBoxLayout()
        preview_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label = QLabel()
        self.preview_label.setFixedSize(96, 96)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.color_name_label = QLabel()
        self.color_name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_col.addWidget(self.preview_label)
        preview_col.addWidget(self.color_name_label)
        color_outer.addLayout(preview_col)

        palette_col = QVBoxLayout()
        grid = QGridLayout()
        grid.setSpacing(6)
        for idx, (name, hex_code) in enumerate(COLOR_PRESETS):
            btn = QPushButton(name)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda _checked=False, code=hex_code: self.select_color(code))
            self._preset_buttons[hex_code.upper()] = btn
            grid.addWidget(btn, idx // 2, idx % 2)
        palette_col.addLayout(grid)

        self.custom_color_btn = QPushButton("自定义颜色…")
        self.custom_color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.custom_color_btn.clicked.connect(self._pick_custom_color)
        palette_col.addWidget(self.custom_color_btn)
        color_outer.addLayout(palette_col, stretch=1)
        root.addWidget(color_group)

        param_group = QGroupBox("提醒与动画参数")
        form = QFormLayout(param_group)
        form.setSpacing(8)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 240)
        self.interval_spin.setSuffix(" 分钟")
        self.interval_spin.setValue(self._base_config.reminder_interval_minutes)
        form.addRow("提醒间隔：", self.interval_spin)

        self.size_spin = QSpinBox()
        self.size_spin.setRange(84, 220)
        self.size_spin.setSingleStep(4)
        self.size_spin.setSuffix(" px")
        self.size_spin.setValue(self._base_config.base_size)
        form.addRow("平时宠物大小：", self.size_spin)

        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(1.2, 4.0)
        self.scale_spin.setDecimals(1)
        self.scale_spin.setSingleStep(0.1)
        self.scale_spin.setSuffix(" 倍")
        self.scale_spin.setValue(self._base_config.dance_scale)
        form.addRow("跳舞变大倍数：", self.scale_spin)

        self.show_bubble_check = QCheckBox("显示气泡提醒文字")
        self.show_bubble_check.setChecked(self._base_config.show_bubble)
        form.addRow(self.show_bubble_check)

        self.sound_check = QCheckBox("跳舞提醒时播放轻柔提示音")
        self.sound_check.setChecked(self._base_config.sound_enabled)
        form.addRow(self.sound_check)

        self.always_on_top_check = QCheckBox("宠物窗口始终置顶")
        self.always_on_top_check.setChecked(self._base_config.always_on_top)
        form.addRow(self.always_on_top_check)

        root.addWidget(param_group)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn is not None:
            ok_btn.setText("保存设置")
        if cancel_btn is not None:
            cancel_btn.setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _pick_custom_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._selected_color), self, "选择墩墩鸡颜色")
        if chosen.isValid():
            self.select_color(chosen.name())

    def select_color(self, hex_color: str) -> None:
        normalized = normalize_hex_color(hex_color, self._selected_color)
        self._selected_color = normalized

        pix = create_chicken_pixmap(88, normalized)
        self.preview_label.setPixmap(pix)
        self.setWindowIcon(QIcon(create_chicken_pixmap(64, normalized)))

        preset_name = color_preset_name(normalized)
        label_text = f"{preset_name} ({normalized})" if preset_name else f"自定义 ({normalized})"
        self.color_name_label.setText(label_text)

        for code, btn in self._preset_buttons.items():
            qcol = QColor(code)
            text_color = "#FFFFFF" if qcol.lightnessF() < 0.42 else "#332920"
            border = "2px solid #F59E0B" if code == normalized else "1px solid #C8BFB3"
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {code}; color: {text_color}; "
                f"border: {border}; border-radius: 6px; padding: 2px 6px; font-weight: 500; }}"
            )

    def result_config(self) -> PetConfig:
        self.interval_spin.interpretText()
        self.size_spin.interpretText()
        self.scale_spin.interpretText()

        return PetConfig(
            reminder_interval_minutes=self.interval_spin.value(),
            base_size=self.size_spin.value(),
            dance_scale=self.scale_spin.value(),
            sound_enabled=self.sound_check.isChecked(),
            always_on_top=self.always_on_top_check.isChecked(),
            show_bubble=self.show_bubble_check.isChecked(),
            body_color=self._selected_color,
            last_x=self._base_config.last_x,
            last_y=self._base_config.last_y,
        ).clamp()

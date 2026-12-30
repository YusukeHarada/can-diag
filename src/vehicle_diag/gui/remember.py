"""入力欄の内容を保存し、次に起動したときに戻す。"""

from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox

Field = QComboBox | QLineEdit | QSpinBox | QDoubleSpinBox


def save(settings: QSettings, fields: dict[str, Field]) -> None:
    for key, field in fields.items():
        if isinstance(field, QComboBox):
            settings.setValue(key, field.currentText())
        elif isinstance(field, QLineEdit):
            settings.setValue(key, field.text())
        else:
            settings.setValue(key, field.value())


def restore(settings: QSettings, fields: dict[str, Field]) -> None:
    """保存されていない項目と、読めない値の項目は、今の内容のままにする。"""
    for key, field in fields.items():
        value = settings.value(key)
        if value is None:
            continue
        if isinstance(field, QComboBox):
            field.setCurrentText(str(value))
        elif isinstance(field, QLineEdit):
            field.setText(str(value))
        else:
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            field.setValue(int(number) if isinstance(field, QSpinBox) else number)

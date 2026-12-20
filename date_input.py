"""Optional reading date input with a localized calendar and ISO storage."""
from tooltip_security import safe_tooltip
from translations import locale_name, date_placeholder, format_ui_date
from datetime import date

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtGui import QIcon, QTransform
from PySide6.QtWidgets import QCalendarWidget, QDialog, QHBoxLayout, QLineEdit, QVBoxLayout, QToolButton

from modern_ui import button, dialog_footer, tx, ui_icon
from reading_features import normalize_date_input
from theme import ROOT



class DateInput(QLineEdit):
    def __init__(self, value, theme, parent=None, *, allow_future=False):
        super().__init__(parent)
        self.theme = theme
        self.allow_future = allow_future
        self.setObjectName('readingDate')
        self.setPlaceholderText(date_placeholder())
        self.setMaxLength(10)
        self.setMinimumHeight(36)
        self.set_date(value)
        self.calendar_action = self.addAction(ui_icon('calendar', theme), QLineEdit.ActionPosition.TrailingPosition)
        self.calendar_action.setText(tx('Takvim aç', 'Open calendar'))
        calendar_hint = tx('Takvimden tarih seç', 'Choose a date from the calendar') + ' (Alt+Down)'
        self.calendar_action.setToolTip(safe_tooltip(calendar_hint))
        self.setAccessibleDescription(calendar_hint)
        self.calendar_action.triggered.connect(self.open_calendar)
        self.clear_action = self.addAction(ui_icon('close', theme), QLineEdit.ActionPosition.TrailingPosition)
        self.clear_action.setText(tx('Tarihi temizle', 'Clear date'))
        self.clear_action.setToolTip(safe_tooltip(self.clear_action.text()))
        self.clear_action.triggered.connect(self.clear)
        self.textChanged.connect(self.update_actions)
        self.update_actions()
        self.editingFinished.connect(self.normalize_display)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Down and event.modifiers() == Qt.KeyboardModifier.AltModifier and not self.isReadOnly():
            event.accept()
            self.open_calendar()
            return
        super().keyPressEvent(event)

    def date_text(self):
        return normalize_date_input(self.text())

    def set_date(self, value):
        if value:
            try:
                parsed = date.fromisoformat(normalize_date_input(value))
                value = format_ui_date(parsed.isoformat())
            except ValueError:
                pass
        self.setText(value or '')

    def normalize_display(self):
        self.set_date(self.date_text())

    def update_actions(self, *_):
        self.clear_action.setVisible(bool(self.text()))

    def open_calendar(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(tx('Tarih seç', 'Choose date'))
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        calendar = QCalendarWidget(dlg)
        calendar.setObjectName('readingCalendar')
        calendar.setLocale(QLocale(locale_name()))
        calendar.setFirstDayOfWeek(QLocale(locale_name()).firstDayOfWeek())
        calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        calendar.setMinimumDate(QDate(1, 1, 1))
        calendar.setMaximumDate(QDate(9999, 12, 31) if self.allow_future else QDate.currentDate())
        calendar.setGridVisible(False)
        chevron = QIcon(str(ROOT / 'assets' / f'toggle_down_{self.theme.lower()}.svg')).pixmap(16, 16)
        for name, angle, caption in (('qt_calendar_prevmonth', 90, tx('Önceki ay', 'Previous month')),
                                     ('qt_calendar_nextmonth', -90, tx('Sonraki ay', 'Next month'))):
            control = calendar.findChild(QToolButton, name)
            if control is not None:
                control.setAccessibleName(caption)
                control.setToolTip(safe_tooltip(caption))
                control.setArrowType(Qt.ArrowType.NoArrow)
                control.setIcon(QIcon(chevron.transformed(QTransform().rotate(angle), Qt.TransformationMode.SmoothTransformation)))
        selected = QDate.fromString(self.date_text(), Qt.DateFormat.ISODate)
        if selected.isValid() and selected <= calendar.maximumDate():
            calendar.setSelectedDate(selected)
        else:
            calendar.setSelectedDate(QDate.currentDate())
        layout.addWidget(calendar)
        shortcuts = QHBoxLayout()
        today = button(tx('Bugün', 'Today'), lambda: calendar.setSelectedDate(QDate.currentDate()), 'quiet')
        today.setAutoDefault(False)
        shortcuts.addWidget(today)
        shortcuts.addStretch()
        clear = button(tx('Tarihi temizle', 'Clear date'), lambda: dlg.done(2), 'quiet')
        clear.setAutoDefault(False)
        shortcuts.addWidget(clear)
        layout.addLayout(shortcuts)
        layout.addLayout(dialog_footer(tx('Vazgeç', 'Cancel'), dlg.reject, tx('Seç', 'Select'), dlg.accept))
        calendar.activated.connect(lambda _: dlg.accept())
        result = dlg.exec()
        if result == QDialog.DialogCode.Accepted:
            self.set_date(calendar.selectedDate().toString(Qt.DateFormat.ISODate))
        elif result == 2:
            self.clear()
        dlg.deleteLater()

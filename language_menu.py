"""Theme-aware language picker anchored to the sidebar footer."""
from tooltip_security import safe_tooltip
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFrame, QListWidget,
                               QListWidgetItem, QVBoxLayout)
from popup_geometry import menu_position
from theme import PALETTES
from translations import language_options, get_language


def _marker(color=None, ratio=1.0):
    size = 16
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    if color:
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(3, 8, 7, 12)
        painter.drawLine(7, 12, 13, 4)
        painter.end()
    return QIcon(pixmap)


class LanguageMenu(QDialog):
    """A transient picker; only an explicit activation changes the language."""
    def __init__(self, parent, anchor, theme):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.anchor = anchor
        self.selected_code = None
        self.setObjectName('languageMenu')
        self.setAccessibleName(anchor.accessibleName())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        p = PALETTES[theme]
        selected_bg = '#3E325A' if theme == 'Dark' else '#E9E1FA'
        selected_fg = '#EEE8FF' if theme == 'Dark' else '#4E148C'
        self.setStyleSheet(f'''
            QDialog#languageMenu {{ background:transparent; border:0; }}
            QFrame#languagePanel {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:12px; }}
            QListWidget#languageRows {{ background:transparent; color:{p['text']}; border:0; padding:0; outline:0; }}
            QListWidget#languageRows::item {{ background:transparent; border:1px solid transparent; border-radius:7px; padding:3px 8px; }}
            QListWidget#languageRows::item:hover {{ background:{p['soft']}; color:{p['onsoft']}; }}
            QListWidget#languageRows::item:selected {{ background:{selected_bg}; color:{selected_fg}; border:1px solid transparent; }}
            QListWidget#languageRows::item:selected:focus {{ border-color:{p['accent']}; }}
            QListWidget#languageRows QScrollBar:vertical {{ background:transparent; width:9px; margin:2px 1px; }}
            QListWidget#languageRows QScrollBar::handle:vertical {{ background:{p['scroll']}; border-radius:3px; min-height:24px; }}
            QListWidget#languageRows QScrollBar::add-line:vertical, QListWidget#languageRows QScrollBar::sub-line:vertical {{ height:0; }}
            QListWidget#languageRows QScrollBar::add-page:vertical, QListWidget#languageRows QScrollBar::sub-page:vertical {{ background:transparent; }}
        ''')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        panel = QFrame(self)
        panel.setObjectName('languagePanel')
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout.addWidget(panel)
        inner = QVBoxLayout(panel)
        inner.setContentsMargins(7, 7, 7, 7)
        self.rows = QListWidget(panel)
        self.rows.setObjectName('languageRows')
        self.rows.setAccessibleName(anchor.accessibleName())
        self.rows.setIconSize(QSize(16, 16))
        self.rows.setSpacing(1)
        self.rows.setMouseTracking(True)
        self.rows.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rows.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.rows.setTextElideMode(Qt.TextElideMode.ElideRight)
        inner.addWidget(self.rows)
        ratio = max(1.0, anchor.devicePixelRatioF())
        check = _marker(selected_fg, ratio)
        blank = _marker(ratio=ratio)
        self.row_height = max(32, self.rows.fontMetrics().height() + 12)
        for name, code in language_options():
            active = code == get_language()
            item = QListWidgetItem(check if active else blank, name)
            item.setData(Qt.ItemDataRole.UserRole, code)
            item.setSizeHint(QSize(0, self.row_height))
            item.setToolTip(safe_tooltip(name))
            if active:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            self.rows.addItem(item)
            if active:
                self.rows.setCurrentItem(item)
        self.rows.itemClicked.connect(self._activate)
        self.rows.itemActivated.connect(self._activate)
        self.rows.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _activate(self, item):
        self.selected_code = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            item = self.rows.currentItem()
            if item is not None:
                self._activate(item)
                event.accept()
                return
        super().keyPressEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.rows.setFocus(Qt.FocusReason.PopupFocusReason)
        item = self.rows.currentItem()
        if item is not None:
            self.rows.scrollToItem(item, QAbstractItemView.ScrollHint.EnsureVisible)

    def open_at_anchor(self):
        # Use the actual sidebar contents, not the narrow TR/EN footer button.
        sidebar = self.anchor.parentWidget()
        while sidebar is not None and sidebar.objectName() != 'sidebar':
            sidebar = sidebar.parentWidget()
        if sidebar is None:
            left = self.anchor.mapToGlobal(QPoint(0, 0)).x()
            width = max(192, self.anchor.width())
        else:
            margins = sidebar.layout().contentsMargins()
            left = sidebar.mapToGlobal(QPoint(margins.left(), 0)).x()
            width = sidebar.width() - margins.left() - margins.right()
        point = self.anchor.mapToGlobal(QPoint(0, 0))
        screen = QGuiApplication.screenAt(self.anchor.mapToGlobal(self.anchor.rect().center())) or self.anchor.screen()
        bounds = screen.availableGeometry()
        available = (bounds.x(), bounds.y(), bounds.width(), bounds.height())
        height = self.rows.count() * (self.row_height + 2) + 18
        width = min(max(1, width), max(1, bounds.width() - 16))
        # Prefer one side of the button; scroll on compact screens.
        room_above = point.y() - bounds.top() - 12
        room_below = bounds.y() + bounds.height() - (point.y() + self.anchor.height()) - 12
        height = min(height, max(1, room_above, room_below))
        self.setFixedSize(width, height)
        x, y = menu_position((left, point.y(), width, self.anchor.height()),
                             (width, height), available)
        self.move(x, y)
        return self.exec()

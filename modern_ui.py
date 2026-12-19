"""Shared Qt controls, menus and localized dialog helpers."""
from PySide6.QtCore import Qt, QSize, QPoint, QRect
from PySide6.QtGui import QIcon, QPalette, QGuiApplication
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QFrame, QListView, QApplication
from translations import get_language, get_text, translate, translate_format
from theme import ROOT
from popup_geometry import menu_position


def tx(tr, en):
    return translate(tr, en)


def txf(tr, en, *values):
    return translate_format(tr, en, *values)

def text(key):
    return get_text(key).strip()


def ui_icon(name, theme, white=False):
    suffix = 'white' if white else theme.lower()
    return QIcon(str(ROOT / 'assets' / 'outline' / f'{name}_{suffix}.svg'))


def with_icon(widget, name, theme, white=False, size=18):
    widget.setIcon(ui_icon(name, theme, white))
    widget.setIconSize(QSize(size, size))
    return widget


def exec_action_menu(menu, anchor):
    """Open a menu inside the anchor monitor's usable screen area."""
    if isinstance(anchor, QPoint):
        rect = QRect(anchor, QSize(1, 1))
    else:
        rect = QRect(anchor.mapToGlobal(QPoint(0, 0)), anchor.size())
    screen = QGuiApplication.screenAt(rect.center())
    if screen is None:
        parent = menu.parentWidget()
        screen = parent.screen() if parent is not None else QGuiApplication.primaryScreen()
    if screen is None:
        return menu.exec(rect.bottomLeft())
    menu.ensurePolished()
    hint = menu.sizeHint()
    bounds = screen.availableGeometry()
    x, y = menu_position(
        (rect.x(), rect.y(), rect.width(), rect.height()),
        (hint.width(), hint.height()),
        (bounds.x(), bounds.y(), bounds.width(), bounds.height()),
    )
    return menu.exec(QPoint(x, y))


def themed_scroll(scroll, content):
    scroll.setObjectName('dialogScroll')
    scroll.viewport().setObjectName('dialogViewport')
    scroll.viewport().setAttribute(Qt.WA_StyledBackground, True)
    content.setObjectName('dialogSurface')
    content.setAttribute(Qt.WA_StyledBackground, True)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setWidget(content)


def divider():
    line = QFrame()
    line.setObjectName('dialogDivider')
    line.setFixedHeight(1)
    return line


def dialog_footer(cancel_text, cancel, action_text, action):
    row = QHBoxLayout()
    row.setSpacing(8)
    row.addStretch()
    back = button(cancel_text, cancel)
    back.setMinimumWidth(88)
    row.addWidget(back)
    save = button(action_text, action, 'primary')
    save.setMinimumWidth(100)
    save.setDefault(True)
    row.addWidget(save)
    return row


def confirm_delete(parent, title, message, action_text):
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(360)
    dlg.resize(430, 190)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(24, 20, 24, 20)
    root.setSpacing(12)
    root.addWidget(label(title, 'dialogTitle', True))
    root.addWidget(label(message, '', True))
    root.addStretch(1)
    root.addWidget(divider())
    row = QHBoxLayout()
    row.setSpacing(8)
    row.addStretch()
    cancel = button(text('cancel'), dlg.reject)
    cancel.setMinimumWidth(92)
    cancel.setDefault(True)
    remove = button(action_text, dlg.accept, 'confirmDelete')
    remove.setMinimumWidth(110)
    remove.setAutoDefault(False)
    row.addWidget(cancel)
    row.addWidget(remove)
    root.addLayout(row)
    cancel.setFocus()
    return dlg.exec() == QDialog.DialogCode.Accepted


def localized_notice(parent, title, message):
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(360)
    dlg.resize(430, 180)
    root = QVBoxLayout(dlg)
    root.setContentsMargins(24, 20, 24, 20)
    root.setSpacing(12)
    root.addWidget(label(title, 'dialogTitle', True))
    root.addWidget(label(message, '', True))
    root.addStretch(1)
    root.addWidget(divider())
    row = QHBoxLayout()
    row.addStretch()
    ok = button(tx('Tamam', 'OK'), dlg.accept, 'primary')
    ok.setMinimumWidth(100)
    ok.setDefault(True)
    row.addWidget(ok)
    root.addLayout(row)
    ok.setFocus()
    dlg.exec()


def label(value='', role='', wrap=False):
    w = QLabel(str(value))
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(wrap)
    if role:
        w.setObjectName(role)
    return w


def button(value, callback=None, role='', tip=None):
    w = QPushButton(value)
    w.setCursor(Qt.PointingHandCursor)
    if role:
        w.setObjectName(role)
    if callback:
        w.clicked.connect(callback)
    if tip:
        w.setToolTip(tip)
        w.setAccessibleName(tip)
    return w


class ShelfyComboBox(QComboBox):
    def showPopup(self):
        view = self.view()
        popup = view.window()
        if popup is not self.window() and popup.isWindow():
            popup.setObjectName('shelfyComboContainer')
            # Set an explicit opaque palette on the popup and its viewport;
            # native Windows dark-mode colors must not bleed into light mode.
            palette = QPalette(self.palette())
            surface = palette.color(QPalette.ColorRole.Base)
            palette.setColor(QPalette.ColorRole.Window, surface)
            popup.setPalette(palette)
            popup.setAutoFillBackground(True)
            popup.setAttribute(Qt.WA_StyledBackground, True)
            view.setPalette(palette)
            view.viewport().setPalette(palette)
            view.viewport().setAutoFillBackground(True)
            # The popup is a separate Qt window; give it the current theme
            # explicitly, rather than depending on QMainWindow inheritance.
            owner = self
            while owner is not None and not owner.styleSheet():
                owner = owner.parentWidget()
            popup.setStyleSheet(owner.styleSheet() if owner is not None else QApplication.instance().styleSheet())
        super().showPopup()


def combo(items, editable=False):
    w = ShelfyComboBox()
    w.setEditable(editable)
    view = QListView(w)
    view.setObjectName('comboPopup')
    view.setSpacing(1)
    view.setUniformItemSizes(True)
    view.setMouseTracking(True)
    w.setView(view)
    w.setMaxVisibleItems(9)
    if editable:
        w.setInsertPolicy(QComboBox.NoInsert)
    for name, value in items:
        w.addItem(name, value)
    return w


def set_combo(w, value):
    ix = w.findData(value)
    if ix >= 0:
        w.setCurrentIndex(ix)

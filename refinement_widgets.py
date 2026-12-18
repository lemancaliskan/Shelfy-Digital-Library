"""Internal collection drag/drop and table column preferences."""
import json
from PySide6.QtCore import Qt, QMimeData, QTimer, QObject, QEvent
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget, QMenu, QHeaderView
from modern_ui import tx

MIME = 'application/x-shelfy-books'


def start_drag(widget, app, ids):
    if not ids:
        return
    mime = QMimeData()
    mime.setData(MIME, json.dumps({'token': app.drag_token, 'ids': list(ids)}).encode())
    drag = QDrag(widget)
    drag.setMimeData(mime)
    drag.exec(Qt.CopyAction)
    drag.deleteLater()


class CardDrag(QObject):
    def __init__(self, card, app):
        super().__init__(card)
        self.card, self.app, self.origin = card, app, None
        for widget in (card.cover, card.title):
            widget.installEventFilter(self)

    def eventFilter(self, widget, event):
        if event.type() == QEvent.MouseButtonPress:
            self.origin = event.position().toPoint() if event.button() == Qt.LeftButton else None
        elif event.type() == QEvent.MouseButtonRelease:
            self.origin = None
        elif event.type() == QEvent.MouseMove and self.origin is not None and event.buttons() & Qt.LeftButton:
            if (event.position().toPoint()-self.origin).manhattanLength() >= QApplication.startDragDistance():
                self.origin = None
                widget.setDown(False)
                book_id = self.card.book['id']
                ids = self.app.selected_ids if self.app.selecting and book_id in self.app.selected_ids else [book_id]
                start_drag(widget, self.app, ids)
                return True
        return super().eventFilter(widget, event)


class CollectionDropButton(QPushButton):
    def __init__(self, app, name):
        super().__init__(name or tx('Koleksiyonlar', 'Collections'))
        self.app, self.name = app, name
        self.setObjectName('nav')
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(name or tx('Kitabı buraya bırakıp koleksiyon seç', 'Drop books here to choose a collection'))
        self.setAccessibleName(name or tx('Koleksiyonlar', 'Collections'))
        self.setAcceptDrops(True)
        self.clicked.connect(lambda: app.select_scope('list', name) if name is not None else app.open_collections())

    def ids(self, event):
        if event.source() is None or not event.mimeData().hasFormat(MIME):
            return []
        try:
            payload = json.loads(bytes(event.mimeData().data(MIME)))
            ids = payload['ids']
            if payload['token'] == self.app.drag_token and isinstance(ids, list) and all(isinstance(x, str) for x in ids):
                return ids
        except (ValueError, TypeError, KeyError):
            pass
        return []

    def dragEnterEvent(self, event):
        if self.ids(event):
            self.setProperty('dropTarget', True)
            self.style().unpolish(self)
            self.style().polish(self)
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dragMoveEvent(self, event):
        if self.ids(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def reset_drop(self):
        self.setProperty('dropTarget', False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragLeaveEvent(self, event):
        self.reset_drop()
        event.accept()

    def dropEvent(self, event):
        ids = self.ids(event)
        self.reset_drop()
        if ids:
            event.setDropAction(Qt.CopyAction)
            event.accept()
            app, name = self.app, self.name
            QTimer.singleShot(0, app, lambda: app.add_to_collection(ids, name) if name is not None else app.choose_drop_collection(ids))


class LibraryTable(QTableWidget):
    def __init__(self, app):
        super().__init__(0, 6)
        self.app = app
        self.setDragEnabled(True)
        self.setDragDropMode(QTableWidget.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.CopyAction)
        self.horizontalHeader().setContextMenuPolicy(Qt.CustomContextMenu)
        self.horizontalHeader().customContextMenuRequested.connect(self.column_menu)
        self._column_scope = None
        self._loading_columns = False
        self._widths = [240, 160, 130, 130, 110, 120]
        self.horizontalHeader().sectionResized.connect(self.save_columns)

    def startDrag(self, actions):
        rows = {index.row() for index in self.selectedIndexes()}
        ids = [self.app.shown[r]['id'] for r in sorted(rows) if 0 <= r < len(self.app.shown)]
        if self.app.selecting and ids and set(ids) <= self.app.selected_ids:
            ids = self.app.selected_ids
        start_drag(self, self.app, ids)

    def configure_columns(self, loan_view):
        scope = 'loans' if loan_view else 'library'
        if self._column_scope == scope:
            return
        self._loading_columns = True
        self._column_scope = scope
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setMinimumSectionSize(56)
        widths = [240, 160, 130, 130, 110, 120]
        self._widths = widths.copy()
        try:
            saved = json.loads(self.app.settings.value('table_columns/'+scope, '{}'))
            for c in range(6):
                self.setColumnHidden(c, False)
                width = saved.get('widths', widths)[c]
                self._widths[c] = max(56, min(1200, int(width or widths[c])))
                self.setColumnWidth(c, self._widths[c])
                self.setColumnHidden(c, c != 0 and c in saved.get('hidden', []))
        except (ValueError, TypeError, IndexError, AttributeError):
            self._widths = widths.copy()
            for c, width in enumerate(widths):
                self.setColumnHidden(c, False)
                self.setColumnWidth(c, width)
        finally:
            self._loading_columns = False

    def save_columns(self, *_):
        if self._loading_columns or self._column_scope is None:
            return
        for c in range(6):
            if not self.isColumnHidden(c) and self.columnWidth(c) > 0:
                self._widths[c] = self.columnWidth(c)
        self.app.settings.setValue('table_columns/'+self._column_scope, json.dumps({
            'hidden': [c for c in range(1, 6) if self.isColumnHidden(c)],
            'widths': self._widths}))

    def column_menu(self, pos):
        menu = QMenu(self)
        for c in range(1, 6):
            action = menu.addAction(self.horizontalHeaderItem(c).text())
            action.setCheckable(True)
            action.setChecked(not self.isColumnHidden(c))
            action.toggled.connect(lambda shown, i=c: self.toggle_column(i, shown))
        menu.addSeparator()
        menu.addAction(tx('Varsayılana dön', 'Reset columns'), self.reset_columns)
        menu.exec(self.horizontalHeader().mapToGlobal(pos))

    def toggle_column(self, column, visible):
        if not 1 <= column < 6:
            return
        self._loading_columns = True
        try:
            self.setColumnHidden(column, not visible)
            if visible:
                self.setColumnWidth(column, self._widths[column])
        finally:
            self._loading_columns = False
        self.save_columns()

    def reset_columns(self):
        scope = self._column_scope
        if scope:
            self.app.settings.remove('table_columns/'+scope)
            self._column_scope = None
            self.configure_columns(scope == 'loans')

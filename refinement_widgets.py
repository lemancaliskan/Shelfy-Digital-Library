"""Internal collection drag/drop and table column preferences."""
from tooltip_security import safe_tooltip
from safe_json import parse_json
import json
from PySide6.QtCore import Qt, QMimeData, QTimer, QObject, QEvent
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget, QMenu, QHeaderView, QStyledItemDelegate, QStyleOptionViewItem, QStyle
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
            widget.setContextMenuPolicy(Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(lambda point,w=widget: self.app.book_menu(self.card.book,w.mapToGlobal(point)) if not self.app.selecting else None)

    def eventFilter(self, widget, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down) and event.modifiers() == Qt.NoModifier:
            cards=self.app.cards
            if self.card in cards:
                i=cards.index(self.card)
                cols=max(1,self.app.columns)
                target=i+{Qt.Key_Left:-1,Qt.Key_Right:1,Qt.Key_Up:-cols,Qt.Key_Down:cols}[event.key()]
                if 0<=target<len(cards):
                    next_card=cards[target]
                    next_card.cover.setFocus(Qt.OtherFocusReason)
                    self.app.scroll.ensureWidgetVisible(next_card,8,8)
                return True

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
        self.setToolTip(safe_tooltip(name or tx('Kitabı buraya bırakıp koleksiyon seç', 'Drop books here to choose a collection')))
        self.setAccessibleName(name or tx('Koleksiyonlar', 'Collections'))
        self.setAcceptDrops(True)
        self.clicked.connect(lambda: app.select_scope('list', name) if name is not None else app.open_collections())

    def ids(self, event):
        if event.source() is None or not event.mimeData().hasFormat(MIME):
            return []
        try:
            payload = parse_json(bytes(event.mimeData().data(MIME)), limit=4*1024**2)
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


class LibraryRowDelegate(QStyledItemDelegate):
    """Keep row selection visible without a native focus rectangle on one cell."""
    @staticmethod
    def row_option(option):
        result = QStyleOptionViewItem(option)
        result.state &= ~QStyle.StateFlag.State_HasFocus
        return result

    def paint(self, painter, option, index):
        super().paint(painter, self.row_option(option), index)


class LibraryTable(QTableWidget):
    def __init__(self, app):
        super().__init__(0, 6)
        self.setObjectName("libraryTable")
        self.setItemDelegate(LibraryRowDelegate(self))
        self.app = app
        self.setDragEnabled(True)
        self.setDragDropMode(QTableWidget.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.CopyAction)
        self.horizontalHeader().setContextMenuPolicy(Qt.CustomContextMenu)
        self.horizontalHeader().customContextMenuRequested.connect(self.column_menu)
        self._column_scope = None
        self._loading_columns = False
        self._widths = [240, 160, 130, 130, 110, 120]
        self._fit_enabled = True
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self.fit_columns)
        self.horizontalHeader().sectionResized.connect(self.column_resized)
        self.viewport().installEventFilter(self)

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
        header.setStretchLastSection(False)
        self._fit_enabled = True
        widths = [240, 160, 130, 130, 110, 120]
        self._widths = widths.copy()
        try:
            saved = parse_json(self.app.settings.value('table_columns/'+scope, '{}').encode('utf-8'), limit=16*1024)
            self._fit_enabled = saved.get('fit', True) is not False
            for c in range(6):
                self.setColumnHidden(c, False)
                width = saved.get('widths', widths)[c]
                self._widths[c] = max(56, min(1200, int(width or widths[c])))
                self.setColumnWidth(c, self._widths[c])
                self.setColumnHidden(c, c != 0 and c in saved.get('hidden', []))
        except (ValueError, TypeError, IndexError, AttributeError, KeyError):
            self._widths = widths.copy()
            for c, width in enumerate(widths):
                self.setColumnHidden(c, False)
                self.setColumnWidth(c, width)
        finally:
            self._loading_columns = False
        self.fit_columns()

    def eventFilter(self, obj, event):
        if obj is self.viewport() and event.type() == QEvent.Resize and hasattr(self,'_fit_timer'):
            self._fit_timer.start()
        return super().eventFilter(obj, event)

    def fit_columns(self):
        if self._loading_columns or self._column_scope is None or getattr(self.app,'_closing',False):
            return
        self._loading_columns = True
        try:
            visible = [c for c in range(6) if not self.isColumnHidden(c)]
            if not visible:
                return
            # Keep every user-defined width; let the book-title column absorb
            # only unused space. Do not persist the transient extra width.
            extra = max(0, self.viewport().width() - sum(self._widths[c] for c in visible)) if self._fit_enabled else 0
            for c in visible:
                self.setColumnWidth(c, self._widths[c] + (extra if c == 0 else 0))
        finally:
            self._loading_columns = False

    def column_resized(self, column, old, new):
        if self._loading_columns or self._column_scope is None or new <= 0 or self.isColumnHidden(column):
            return
        if column == 0 and self._fit_enabled:
            # Explicit title resizing disables auto fit rather than fighting the user.
            self._fit_enabled = False
        self._widths[column] = max(56, min(1200,new))
        self.save_columns()
        self._fit_timer.start()

    def set_fit(self, enabled):
        self._fit_enabled = bool(enabled)
        self.fit_columns()
        self.save_columns()

    def save_columns(self, *_):
        if self._loading_columns or self._column_scope is None:
            return
        self.app.settings.setValue('table_columns/'+self._column_scope, json.dumps({
            'hidden': [c for c in range(1, 6) if self.isColumnHidden(c)],
            'widths': self._widths, 'fit': self._fit_enabled}))

    def column_menu(self, pos):
        menu = QMenu(self)
        for c in range(1, 6):
            action = menu.addAction(self.horizontalHeaderItem(c).text())
            action.setCheckable(True)
            action.setChecked(not self.isColumnHidden(c))
            action.toggled.connect(lambda shown, i=c: self.toggle_column(i, shown))
        menu.addSeparator()
        fit = menu.addAction(tx('Genişliği ekrana uyarla', 'Fit table to width'))
        fit.setCheckable(True)
        fit.setChecked(self._fit_enabled)
        fit.toggled.connect(self.set_fit)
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
        self.fit_columns()
        self.save_columns()

    def reset_columns(self):
        scope = self._column_scope
        if scope:
            self.app.settings.remove('table_columns/'+scope)
            self._column_scope = None
            self.configure_columns(scope == 'loans')

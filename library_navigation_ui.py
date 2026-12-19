"""Optional reading home, shelf view, and local command search."""
from datetime import date
from PySide6.QtCore import Qt, QSize, QRect, QEvent, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QScrollArea,QDialog,QLineEdit,QListWidget,QListWidgetItem,QLabel,QFrame,QCheckBox,QSizePolicy,QLayout,QAbstractItemView,QPushButton,QSpacerItem)
from translations import get_language, format_book_count
from modern_ui import txf, tx,text,label,button,combo,set_combo,divider,themed_scroll,with_icon,ui_icon
from book_card import cover_pixmap
from reading_ui import progress_bar
from reading_features import progress_of, insights
from library_tools import queue_books, group_books, discovery
from organization import series_groups


def clear_layout(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():
            item.widget().hide(); item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout()); item.layout().deleteLater()


class HomeText(QLabel):
    """One readable line, with the original text available in its tooltip."""
    def __init__(self, value, role, parent=None):
        super().__init__(parent)
        self.full_text = str(value or '')
        self.setObjectName(role)
        self.setTextFormat(Qt.PlainText)
        self.setToolTip(self.full_text)
        self.setAccessibleName(self.full_text)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setText(self.full_text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(self.full_text, Qt.ElideRight,
                                                  max(0, self.contentsRect().width())))


class HomeBookTile(QFrame):
    """Reading spotlight or compact book entry with optional queue number."""
    def __init__(self, app, book, *, active=False, position=None, parent=None):
        super().__init__(parent)
        self.app, self.book = app, book
        self.setObjectName('readingHomeBook' if active else 'homeQueueBook')
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(*( (16, 14, 16, 14) if active else (9, 7, 9, 7)))
        row.setSpacing(12 if active else 9)
        if position is not None:
            order = label(f'{position:02d}', 'homeQueuePosition')
            order.setAlignment(Qt.AlignCenter)
            order.setMinimumWidth(27)
            row.addWidget(order, 0, Qt.AlignVCenter)
        size = QSize(80, 120) if active else QSize(40, 60)
        cover = button('', lambda: app.open_book(book), 'coverButton')
        cover.setIcon(QIcon(cover_pixmap(book, size, app.theme)))
        cover.setIconSize(size)
        cover.setFixedSize(size.width()+4, size.height()+4)
        cover.setAccessibleName(str(book.get('title') or ''))
        cover.setToolTip(str(book.get('title') or ''))
        row.addWidget(cover, 0, Qt.AlignVCenter)
        info = QVBoxLayout()
        info.setSpacing(5 if active else 3)
        info.setAlignment(Qt.AlignVCenter)
        title = HomeText(book.get('title'), 'homeBookTitle', self)
        if active:
            title.setProperty('spotlight', True)
        info.addWidget(title)
        if book.get('author'):
            info.addWidget(HomeText(book.get('author'), 'muted', self))
        if active:
            p, total, percent = progress_of(book)
            info.addSpacing(3)
            info.addWidget(label(f'{p}/{total} · {percent}%' if total else txf('{0} sayfa', '{0} pages', p), 'muted'))
            if percent is not None:
                bar = progress_bar(percent)
                bar.setMaximumWidth(300)
                info.addWidget(bar, 0, Qt.AlignLeft)
                bar.setMinimumWidth(140)
            info.addSpacing(2)
            action = button(tx('İlerlemeyi güncelle', 'Update progress'), lambda: app.quick_progress(book), 'primary')
            action.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            info.addWidget(action, 0, Qt.AlignLeft)
        row.addLayout(info, 1)
        self.setMinimumHeight(size.height() + (32 if active else 18))
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.app.open_book(self.book)
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class HomeMetricButton(QPushButton):
    """Keep the actual widget large enough for its inherited font and icon."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Use the widget rectangle, not the platform style's smaller
        # layout-item rectangle (notably on Windows after a resize).
        self.setAttribute(Qt.WA_LayoutUsesWidgetRect, True)
        self._metrics_ready = False

    def sizeHint(self):
        hint = super().sizeHint()
        metrics = self.fontMetrics()
        return QSize(max(hint.width(), metrics.horizontalAdvance(self.text())
                         + self.iconSize().width() + 20),
                     max(25, metrics.height() + 6))

    def minimumSizeHint(self):
        return self.sizeHint()

    def sync_metrics(self):
        self._metrics_ready = True
        hint = self.sizeHint()
        # A size hint alone is advisory. Enforce the measured minimum on
        # the widget itself so a layout cannot shrink its text or icon.
        if self.minimumSize() != hint or self.maximumSize() != hint:
            self.setFixedSize(hint)
            self.updateGeometry()

    def changeEvent(self, event):
        super().changeEvent(event)
        if getattr(self, '_metrics_ready', False) and event.type() in (
                QEvent.FontChange, QEvent.StyleChange, QEvent.ApplicationFontChange):
            self.sync_metrics()


def metric_button(app, key, caption, count, parent):
    # Parent before polishing so the application stylesheet and font apply.
    tile = HomeMetricButton(format_book_count(count) if key == 'all' and get_language() not in ('TR', 'EN') else f'{count} {caption}', parent)
    tile.setObjectName('headerMetric')
    tile.setCursor(Qt.PointingHandCursor)
    tile.setToolTip(caption)
    tile.clicked.connect(lambda: app.select_metric(key))
    with_icon(tile, key, app.theme, size=14)
    tile.setCheckable(True)
    tile.setChecked(key == 'all')
    tile.setAccessibleName(tile.text())
    # Keep keyboard focus visible, but don't leave a focus border on mouse clicks.
    tile.setFocusPolicy(Qt.TabFocus)
    tile.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    tile.ensurePolished()
    tile.sync_metrics()
    return tile


class HomeSummaryLayout(QLayout):
    """Compact metrics, with a second line only when the full text needs it.

    Place actual widget rectangles rather than platform-dependent style
    rectangles. Separators stay between metrics, never at a line boundary.
    """
    END_SPACE = 22

    def __init__(self, parent):
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(9)
        self.setSizeConstraint(QLayout.SetNoConstraint)

    def addItem(self, item):
        self._items.append(item)
        self.invalidate()

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            item = self._items.pop(index)
            self.invalidate()
            return item
        return None

    def addStretch(self, stretch=1):
        self.addItem(QSpacerItem(self.END_SPACE, 0,
                                 QSizePolicy.Expanding, QSizePolicy.Minimum))

    def _widgets(self):
        return [(item.widget(), item.widget().sizeHint().expandedTo(item.widget().minimumSize()))
                for item in self._items if item.widget() is not None]

    def _rows(self, width):
        available = max(0, width - self.END_SPACE)
        rows, row, used, dot = [], [], 0, None
        gap = self.spacing()
        for widget, size in self._widgets():
            if widget.objectName() == 'headerDot':
                dot = (widget, size)
                continue
            extra = size.width() + (dot[1].width() + 2*gap if row and dot else gap if row else 0)
            if row and used + extra > available:
                rows.append(row)
                row, used = [], 0
            if row and dot:
                row.append(dot)
                used += dot[1].width() + gap
            if row:
                used += gap
            row.append((widget, size))
            used += size.width()
            dot = None
        if row:
            rows.append(row)
        return rows

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        rows = self._rows(width)
        return sum(max(size.height() for _, size in row) for row in rows) + max(0, len(rows)-1)*self.spacing()

    def sizeHint(self):
        widgets = self._widgets()
        width = sum(size.width() for _, size in widgets) + max(0, len(widgets)-1)*self.spacing() + self.END_SPACE
        return QSize(width, self.heightForWidth(width))

    def minimumSize(self):
        widgets = self._widgets()
        return QSize(max((size.width() for _, size in widgets), default=0) + self.END_SPACE,
                     max((size.height() for _, size in widgets), default=0))

    def setGeometry(self, rect):
        super().setGeometry(rect)
        y = rect.y()
        visible_dots = set()
        for row in self._rows(rect.width()):
            height = max(size.height() for _, size in row)
            x = rect.x()
            for widget, size in row:
                if widget.objectName() == 'headerDot':
                    visible_dots.add(widget)
                widget.setGeometry(QRect(x, y + (height-size.height())//2,
                                         size.width(), size.height()))
                x += size.width() + self.spacing()
            y += height + self.spacing()
        for widget, _ in self._widgets():
            if widget.objectName() == 'headerDot':
                visible = widget in visible_dots
                if widget.isHidden() == visible:
                    widget.setVisible(visible)


class ReadingHome(QWidget):
    QUEUE_PAGE_SIZE = 6

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 14)
        root.setSpacing(8)
        self.heading = label('', 'heading')
        root.addWidget(self.heading)
        # The summary is outside the scrolling body and has its own height.
        self.summary = QFrame(self)
        self.summary.setObjectName('homeSummary')
        self.summary.setAttribute(Qt.WA_LayoutUsesWidgetRect, True)
        self.summary.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.metric_row = HomeSummaryLayout(self.summary)
        self.metrics = []
        self._syncing_summary = False
        self.summary.installEventFilter(self)
        root.addWidget(self.summary, 0)
        root.addWidget(divider())
        self.scroll = QScrollArea(self)
        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(0, 7, 10, 12)
        self.body.setSpacing(17)
        self.body.setSizeConstraint(QLayout.SetMinimumSize)
        self.body.setAlignment(Qt.AlignTop)
        themed_scroll(self.scroll, body)
        root.addWidget(self.scroll, 1)
        self.grids = {}
        self.recent_grid = None
        self.queue_grid = None
        self.queue_tiles = []
        self.queued = []
        self.queue_page = 0
        self.scroll.viewport().installEventFilter(self)

    def _sync_summary_metrics(self):
        if self._syncing_summary or not self.metrics:
            return
        self._syncing_summary = True
        try:
            for tile in self.metrics:
                tile.sync_metrics()
            width = self.summary.contentsRect().width()
            height = self.metric_row.heightForWidth(width)
            if self.summary.minimumHeight() != height or self.summary.maximumHeight() != height:
                self.summary.setFixedHeight(height)
            self.metric_row.setGeometry(self.summary.contentsRect())
        finally:
            self._syncing_summary = False

    def eventFilter(self, obj, event):
        if obj is self.summary and event.type() in (QEvent.Resize, QEvent.LayoutRequest, QEvent.Show):
            self._sync_summary_metrics()
        if hasattr(self, 'scroll') and obj is self.scroll.viewport() and event.type() == QEvent.Resize:
            self._adapt_columns()
        return super().eventFilter(obj, event)

    def _grid(self, parent_layout, name, tiles):
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        parent_layout.addLayout(grid)
        self.grids[name] = (grid, tiles, 0)
        return grid

    def _compact_books(self, section, layout, name, books):
        panel = QFrame(section)
        panel.setObjectName('homeQueuePanel')
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(6, 5, 6, 5)
        grid = self._grid(panel_layout, name, [
            HomeBookTile(self.app, book, parent=panel) for book in books
        ])
        layout.addWidget(panel)
        return grid

    def _adapt_columns(self):
        width = self.scroll.viewport().width()
        changed = False
        for name, (grid, tiles, previous) in list(self.grids.items()):
            if name == 'active':
                columns = 2 if width >= 1020 and len(tiles) > 1 else 1
            else:
                columns = 3 if width >= 950 else 2 if width >= 620 else 1
            if previous == columns:
                continue
            changed = True
            for tile in tiles:
                grid.removeWidget(tile)
            for index in range(4):
                grid.setColumnStretch(index, 1 if index < columns else 0)
            for i, tile in enumerate(tiles):
                if name == 'queue' and not self.queued:
                    grid.addWidget(tile, 0, 0, 1, columns)
                else:
                    grid.addWidget(tile, i//columns, i%columns)
            self.grids[name] = (grid, tiles, columns)
        # Ensure the scroll widget's minimum height tracks the reflow.
        if changed:
            self.body.invalidate()
            self.scroll.widget().updateGeometry()

    def _section(self, title, callback=None, action=''):
        box = QWidget()
        col = QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(7)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label(title, 'homeSection'))
        head.addStretch()
        if callback:
            head.addWidget(button(action, callback, 'quiet'))
        col.addLayout(head)
        return box, col, head

    def _empty(self, message):
        panel = QFrame()
        panel.setObjectName('readingHomeBook')
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.addWidget(label(message, 'muted', True))
        return panel

    def _change_queue_page(self, delta):
        self.queue_page += delta
        self._render_queue()

    def _render_queue(self):
        if self.queue_grid is None:
            return
        count = len(self.queued)
        pages = max(1, (count + self.QUEUE_PAGE_SIZE - 1)//self.QUEUE_PAGE_SIZE)
        self.queue_page = max(0, min(self.queue_page, pages-1))
        start = self.queue_page*self.QUEUE_PAGE_SIZE
        stop = min(count, start+self.QUEUE_PAGE_SIZE)
        clear_layout(self.queue_grid)
        self.queue_tiles = [HomeBookTile(self.app, b, position=i+1, parent=self.queue_grid.parentWidget())
                            for i, b in enumerate(self.queued[start:stop], start)]
        if not count:
            self.queue_tiles = [self._empty(tx('Kitap menüsünden sıradaki okumalarını seçebilirsin.', 'Choose your next reads from a book’s action menu.'))]
        self.grids['queue'] = (self.queue_grid, self.queue_tiles, 0)
        self._adapt_columns()
        self.queue_range.setText(f'{start+1}–{stop} / {count}' if count else tx('0 kitap', '0 books'))
        self.queue_prev.setEnabled(self.queue_page > 0)
        self.queue_next.setEnabled(self.queue_page+1 < pages)
        self.queue_prev.setVisible(pages > 1)
        self.queue_next.setVisible(pages > 1)
        self.body.activate()
        self.scroll.widget().updateGeometry()

    def refresh(self):
        self.heading.setText(tx('Okuma alanım', 'My reading space'))
        old_scroll = self.scroll.verticalScrollBar().value()
        self.grids = {}
        self.recent_grid = None
        self.queue_grid = None
        self.queue_tiles = []
        clear_layout(self.body)
        clear_layout(self.metric_row)
        app = self.app
        books = app.db.get_books_for_display()
        by_id = {b['id']: b for b in books}
        self.metrics = []
        captions = [('all', tx('kitap', 'book' if len(books) == 1 else 'books')),
                    ('in_progress', tx('okunuyor', 'reading')),
                    ('read', tx('okundu', 'read')),
                    ('unread', tx('okunacak', 'to read'))]
        for i, (key, caption) in enumerate(captions):
            if i:
                self.metric_row.addWidget(label('·', 'headerDot'))
            count = len(books) if key == 'all' else sum(b.get('reading_status', 'unread') == key for b in books)
            tile = metric_button(app, key, caption, count, self.summary)
            self.metric_row.addWidget(tile)
            self.metrics.append(tile)
        self.metric_row.addStretch(1)
        self._sync_summary_metrics()

        active = [b for b in reversed(books) if b.get('reading_status') == 'in_progress']
        section, col, _ = self._section(tx('Okumaya devam et', 'Continue reading'),
                                        lambda: app.select_metric('in_progress' if active else 'unread'),
                                        tx('Tümünü gör', 'View all') if active else tx('Kitap seç', 'Choose a book'))
        if active:
            self._grid(col, 'active', [HomeBookTile(app, b, active=True, parent=section) for b in active[:2]])
        else:
            col.addWidget(self._empty(tx('Şu anda okuduğun kitap yok.', 'No books currently in progress.')))
        self.body.addWidget(section)

        self.queued = queue_books(books)
        section, col, head = self._section(tx('Sonraki okuyacaklarım', 'Reading queue'))
        self.queue_range = label('', 'muted')
        self.queue_range.setObjectName('homeQueueRange')
        head.addWidget(self.queue_range)
        self.queue_prev = button('‹', lambda: self._change_queue_page(-1), 'homePageArrow', tx('Önceki kitaplar', 'Previous books'))
        self.queue_next = button('›', lambda: self._change_queue_page(1), 'homePageArrow', tx('Sonraki kitaplar', 'Next books'))
        for control in (self.queue_prev, self.queue_next):
            control.setFixedSize(30, 30)
            head.addWidget(control)
        head.addWidget(button(tx('Düzenle', 'Manage'), app.open_queue, 'quiet'))
        queue_panel = QFrame(section)
        queue_panel.setObjectName('homeQueuePanel')
        queue_layout = QVBoxLayout(queue_panel)
        queue_layout.setContentsMargins(6, 5, 6, 5)
        self.queue_grid = self._grid(queue_layout, 'queue', [])
        col.addWidget(queue_panel)
        self.body.addWidget(section)
        self._render_queue()

        year = date.today().year
        goal = app.db.get_reading_goals().get(str(year), 0)
        if goal:
            done = insights(books, year)['completed']
            panel = QFrame()
            panel.setObjectName('readingHomeBook')
            col = QVBoxLayout(panel)
            col.setContentsMargins(14, 12, 14, 12)
            col.setSpacing(8)
            head = QHBoxLayout()
            head.addWidget(label(tx('Yıllık okuma hedefim', 'Annual reading goal'), 'homeSection'))
            head.addStretch()
            head.addWidget(label(f'{done} / {goal}', 'homeBookTitle'))
            col.addLayout(head)
            col.addWidget(progress_bar(min(100, round(done*100/goal))))
            self.body.addWidget(panel)

        recent, recent_col, _ = self._section(tx('Son eklenenler', 'Recently added'), lambda: app.select_metric('all'), tx('Kütüphaneye git', 'Open library'))
        if books:
            self.recent_grid = self._compact_books(recent, recent_col, 'recent', reversed(books[-4:]))
        else:
            recent_col.addWidget(button(tx('İlk kitabını ekle', 'Add your first book'), app.add_book, 'primary'), 0, Qt.AlignLeft)
        self.body.addWidget(recent)
        if app.remember_recent:
            viewed = [by_id[i] for i in app.recent_ids if i in by_id]
            if viewed:
                section, col, _ = self._section(tx('Son görüntülenenler', 'Recently viewed'))
                self._compact_books(section, col, 'viewed', viewed[:4])
                self.body.addWidget(section)
        self._adapt_columns()
        self.body.addStretch(1)
        self.body.activate()
        self.scroll.widget().updateGeometry()
        self.scroll.verticalScrollBar().setValue(old_scroll)


class ShelfBookTile(QWidget):
    """A non-compressible cover and title, with aspect ratio preserved."""
    WIDTH = 126
    COVER = QSize(116, 174)

    def __init__(self, app, book, parent=None):
        super().__init__(parent)
        self.setObjectName('shelfBookTile')
        self.setFixedWidth(self.WIDTH)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 4)
        layout.setSpacing(5)
        self.cover = button('', lambda: app.open_book(book), 'coverButton')
        self.cover.setIcon(QIcon(cover_pixmap(book, self.COVER, app.theme)))
        self.cover.setIconSize(self.COVER)
        self.cover.setFixedSize(self.COVER.width()+4, self.COVER.height()+4)
        self.cover.setAccessibleName(str(book.get('title') or ''))
        self.cover.setToolTip('\n'.join(str(book.get(k) or '') for k in ('title','author')).strip())
        self.cover.setContextMenuPolicy(Qt.CustomContextMenu)
        self.cover.customContextMenuRequested.connect(lambda p: app.book_menu(book, self.cover.mapToGlobal(p)))
        layout.addWidget(self.cover, 0, Qt.AlignHCenter)
        title = label('', 'shelfTitle')
        title.setText(title.fontMetrics().elidedText(str(book.get('title') or ''), Qt.ElideRight, 118))
        title.setToolTip(str(book.get('title') or ''))
        title.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        title.setFixedHeight(max(22, title.fontMetrics().height()+6))
        layout.addWidget(title)
        self.setFixedHeight(layout.sizeHint().height())


class ShelfView(QScrollArea):
    """Scroll the content, never shrink a shelf to fit the viewport."""
    GAP = 12

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.books = []
        self._cols = 0
        self._group = ''
        self.cover_buttons = []
        self.shelf_rows = []
        self._rendering = False
        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(4, 4, 10, 12)
        self.body.setSpacing(14)
        self.body.setSizeConstraint(QLayout.SetMinimumSize)
        self.body.setAlignment(Qt.AlignTop)
        self.toolbar = QWidget(app)
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(4, 0, 4, 0)
        self.group_label = label(tx("Grupla", "Group by"), "muted")
        self.group = combo([])
        self.group.setMaximumWidth(230)
        self.group_choice = combo([])
        self.group_choice.setMaximumWidth(300)
        self.group_choice.setMaxVisibleItems(14)
        self.group_choice.setSizeAdjustPolicy(self.group_choice.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.group_choice.setMinimumContentsLength(12)
        self.group_choice.setAccessibleName(tx("Raf grubu", "Shelf group"))
        self.group_choice.hide()
        bar.addWidget(self.group_label)
        bar.addWidget(self.group)
        bar.addWidget(self.group_choice)
        bar.addStretch()
        self.toolbar.hide()
        self.shelves = QVBoxLayout()
        self.shelves.setSpacing(12)
        self.shelves.setAlignment(Qt.AlignTop)
        self.body.addLayout(self.shelves)
        self.body.addStretch(1)
        themed_scroll(self, body)  # install the layout before setting the scroll widget
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self._resize = QTimer(self)
        self._resize.setSingleShot(True)
        self._resize.setInterval(50)
        self._resize.timeout.connect(self._reflow)
        self.group.currentIndexChanged.connect(self.group_changed)
        self.group_choice.currentIndexChanged.connect(self.group_choice_changed)
        self._choice_field = None
        self.update_preferences()

    def update_preferences(self):
        value = self.app.settings.value('shelf_group','')
        self.group.blockSignals(True)
        self.group.clear()
        for tr,en,k in [('Gruplama yok','No grouping',''),('Yazara göre','By author','author'),('Kategoriye göre','By category','category'),('Seriye göre','By series','series'),('Okuma durumuna göre','By reading status','reading_status')]:
            self.group.addItem(tx(tr,en),k)
        set_combo(self.group,value)
        self.group.setAccessibleName(tx('Kitaplık gruplaması','Shelf grouping'))
        self.group_choice.setAccessibleName(tx("Raf grubu", "Shelf group"))
        self.group.blockSignals(False)
        self.group_label.setText(tx('Grupla','Group by'))

    def group_changed(self,*_):
        self.app.settings.setValue('shelf_group',self.group.currentData())
        self.app.page=0
        self.app.render()

    def group_choice_changed(self, *_):
        self.app.page = 0
        self.app.render()

    def ordered_books(self, books):
        """Browse one group at a time, so hundreds of authors do not create hundreds of empty rows."""
        field = self.group.currentData() or ''
        groups = group_books(books, field)
        previous = self.group_choice.currentData() if self._choice_field == field else None
        self._choice_field = field
        self.group_choice.blockSignals(True)
        try:
            self.group_choice.clear()
            self.group_choice.setVisible(bool(field and groups))
            if not field or not groups:
                return list(books)
            for name, items in groups:
                caption = text(name) if field == 'reading_status' and name in ('read','unread','in_progress') else name
                caption = caption or (tx('Seri dışı kitaplar','Standalone books') if field == 'series' else tx('Belirtilmedi','Unspecified'))
                self.group_choice.addItem(f'{caption} · {len(items)}', name)
            index = self.group_choice.findData(previous) if previous is not None else -1
            self.group_choice.setCurrentIndex(max(0, index))
            return list(groups[self.group_choice.currentIndex()][1])
        finally:
            self.group_choice.blockSignals(False)

    def column_count(self):
        usable = max(1, self.viewport().width() - 14)
        return max(1, (usable + self.GAP)//(ShelfBookTile.WIDTH + self.GAP))

    def render(self, books):
        self._resize.stop()
        self._rendering = True
        try:
            self.books = list(books)
            self._cols = self.column_count()
            self._group = self.group.currentData() or ''
            self.cover_buttons = []
            self.shelf_rows = []
            clear_layout(self.shelves)
            for name, items in group_books(self.books, self._group):
                if self._group:
                    caption = text(name) if self._group=='reading_status' and name in ('read','unread','in_progress') else name
                    if not caption:
                        caption = tx('Seri dışı kitaplar','Standalone books') if self._group=='series' else tx('Belirtilmedi','Unspecified')
                    header = QWidget(self.widget())
                    header.setObjectName('shelfGroupHeader')
                    header.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
                    h = QHBoxLayout(header); h.setContentsMargins(3,8,3,2); h.setSpacing(10)
                    title = label(caption,'shelfGroupTitle',True)
                    h.addWidget(title,1)
                    h.addWidget(label(txf('{0} kitap', '{0} books', len(items)), 'muted'))
                    header.setMinimumHeight(h.sizeHint().height())
                    self.shelves.addWidget(header)
                for start in range(0,len(items),self._cols):
                    shelf = QWidget(self.widget())
                    shelf.setObjectName('shelfRow')
                    shelf.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
                    col = QVBoxLayout(shelf); col.setContentsMargins(0,0,0,4); col.setSpacing(2)
                    row = QHBoxLayout(); row.setSpacing(self.GAP); row.setContentsMargins(0,0,0,0)
                    buttons = []
                    for book in items[start:start+self._cols]:
                        tile = ShelfBookTile(self.app,book,shelf)
                        row.addWidget(tile,0,Qt.AlignTop)
                        tile.cover.installEventFilter(self)
                        self.cover_buttons.append(tile.cover)
                        buttons.append(tile.cover)
                    row.addStretch(1)
                    col.addLayout(row)
                    line=QFrame(shelf); line.setObjectName('shelfLine'); line.setFixedHeight(4); col.addWidget(line)
                    # Each row is a widget with a real minimum height; nested
                    # layouts alone let Qt compress the covers in grouped mode.
                    shelf.setFixedHeight(col.sizeHint().height())
                    self.shelves.addWidget(shelf)
                    self.shelf_rows.append(buttons)
            self.body.activate()
            self.widget().setMinimumHeight(self.body.minimumSize().height())
            self.widget().updateGeometry()
        finally:
            self._rendering = False

    def eventFilter(self,obj,event):
        if obj in self.cover_buttons and event.type()==QEvent.KeyPress and event.modifiers()==Qt.NoModifier and event.key() in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down):
            r,c=next((r,row.index(obj)) for r,row in enumerate(self.shelf_rows) if obj in row)
            key=event.key()
            if key in (Qt.Key_Up,Qt.Key_Down):
                nr=r+(-1 if key==Qt.Key_Up else 1)
                target=self.shelf_rows[nr][min(c,len(self.shelf_rows[nr])-1)] if 0<=nr<len(self.shelf_rows) else None
            else:
                i=self.cover_buttons.index(obj)+(-1 if key==Qt.Key_Left else 1)
                target=self.cover_buttons[i] if 0<=i<len(self.cover_buttons) else None
            if target:
                target.setFocus(Qt.OtherFocusReason); self.ensureWidgetVisible(target,8,8)
            return True
        return super().eventFilter(obj,event)

    def _reflow(self):
        if not self._rendering and not getattr(self.app,'_closing',False) and self.books and self.column_count()!=self._cols:
            offset=self.verticalScrollBar().value()
            focused=next((i for i,b in enumerate(self.cover_buttons) if b.hasFocus()),None)
            self.render(self.books)
            self.verticalScrollBar().setValue(offset)
            if focused is not None and focused<len(self.cover_buttons):
                self.cover_buttons[focused].setFocus(Qt.OtherFocusReason)
                self.ensureWidgetVisible(self.cover_buttons[focused])

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'_resize') and not self._rendering:
            self._resize.start()


class SearchDialog(QDialog):
    """Keyboard-friendly local search across library entities."""
    def __init__(self,app):
        super().__init__(app)
        self.app=app; self.chosen=None; self.rows=[]
        self.setWindowTitle(tx('Hızlı arama','Quick search'))
        self.resize(650,490)
        root=QVBoxLayout(self); root.setContentsMargins(22,20,22,18); root.setSpacing(12)
        root.addWidget(label(self.windowTitle(),'dialogTitle'))
        self.search=QLineEdit(self)
        self.search.setPlaceholderText(tx('Kitap, yazar, seri veya koleksiyon…','Book, author, series or collection…'))
        self.search.setAccessibleName(tx('Hızlı arama','Quick search'))
        self.search.setClearButtonEnabled(True)
        root.addWidget(self.search)
        self.count=label('', 'muted'); root.addWidget(self.count)
        self.list=QListWidget(self); self.list.setObjectName('discoveryResults')
        self.list.setAccessibleName(tx('Arama sonuçları','Search results'))
        self.list.setIconSize(QSize(22,22)); root.addWidget(self.list,1)
        foot=QHBoxLayout(); foot.addWidget(label(tx('↑ ↓ Seç   ·   Enter Aç   ·   Esc Kapat','↑ ↓ Select   ·   Enter Open   ·   Esc Close'),'muted'),1)
        self.open_btn=button(tx('Aç','Open'),self.choose,'primary'); self.open_btn.setAutoDefault(False); foot.addWidget(self.open_btn); root.addLayout(foot)
        self.books=app.db.get_books_for_display()
        self.collections=[('list',n) for n in app.db.get_custom_lists()]+[('smart',x['name']) for x in app.db.get_smart_collections()]
        self.series=[g['name'] for g in series_groups(self.books,app.db.get_series_lengths())]
        self.search.textChanged.connect(self.refresh); self.search.returnPressed.connect(self.choose)
        self.list.itemActivated.connect(lambda _:self.choose()); self.list.currentRowChanged.connect(lambda i:self.open_btn.setEnabled(i>=0))
        self.search.installEventFilter(self); self.refresh(); self.search.setFocus()

    def eventFilter(self,obj,event):
        if obj is self.search and event.type()==QEvent.KeyPress and event.key() in (Qt.Key_Down,Qt.Key_Up):
            if self.rows:
                self.list.setCurrentRow(max(0,min(len(self.rows)-1,self.list.currentRow()+(1 if event.key()==Qt.Key_Down else -1))))
            return True
        return super().eventFilter(obj,event)

    def refresh(self,*_):
        self.rows=discovery(self.books,self.collections,self.series,self.search.text()); self.list.clear()
        kinds={'book':tx('Kitap','Book'),'author':tx('Yazar','Author'),'list':tx('Koleksiyon','Collection'),'smart':tx('Akıllı koleksiyon','Smart collection'),'series':tx('Seri','Series')}
        icons={'book':'all','author':'search','list':'collection','smart':'filter','series':'series'}
        for kind,name,sub,value in self.rows:
            item=QListWidgetItem(ui_icon(icons[kind],self.app.theme),f'{name}\n'+(' · '.join([sub,kinds[kind]]) if sub else kinds[kind]))
            item.setToolTip(f'{name} · {sub or kinds[kind]}'); item.setSizeHint(QSize(0,52)); self.list.addItem(item)
        if self.rows:
            self.list.setCurrentRow(0)
        self.open_btn.setEnabled(bool(self.rows))
        self.count.setText(tx('Aramak için yazmaya başla.','Start typing to search.') if not self.search.text().strip() else txf('{0} sonuç', '{0} results', len(self.rows)) if self.rows else tx('Sonuç bulunamadı.','No results found.'))

    def choose(self):
        n=self.list.currentRow()
        if 0<=n<len(self.rows):self.chosen=self.rows[n]; self.accept()


class QueueDialog(QDialog):
    """Build and reorder a queue without changing the library until Save."""
    def __init__(self,app):
        super().__init__(app); self.app=app
        self.setWindowTitle(tx('Okuma kuyruğu','Reading queue')); self.resize(620,480)
        root=QVBoxLayout(self); root.setContentsMargins(22,20,22,18); root.setSpacing(10)
        root.addWidget(label(self.windowTitle(),'dialogTitle'))
        self.all_books=app.db.get_books_for_display(); self.books=queue_books(self.all_books)
        pick=QHBoxLayout(); self.candidates=combo([]); self.candidates.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.candidates.setAccessibleName(tx('Kuyruğa eklenecek kitap','Book to add to queue'))
        self.add_btn=button(tx('Ekle','Add'),self.add_book); pick.addWidget(self.candidates,1); pick.addWidget(self.add_btn); root.addLayout(pick)
        self.list=QListWidget(self); self.list.setObjectName('queueResults'); self.list.setIconSize(QSize(28,42)); self.list.setAccessibleName(self.windowTitle()); root.addWidget(self.list,1)
        row=QHBoxLayout(); self.count=label('', 'muted'); row.addWidget(self.count,1)
        self.up=button(tx('Yukarı','Up'),lambda:self.move(-1)); self.down=button(tx('Aşağı','Down'),lambda:self.move(1)); self.remove_btn=button(tx('Kaldır','Remove'),self.remove)
        for control in (self.up,self.down,self.remove_btn):row.addWidget(control)
        root.addLayout(row); root.addWidget(divider())
        footer=QHBoxLayout(); footer.addStretch(); footer.addWidget(button(tx('Vazgeç','Cancel'),self.reject)); footer.addWidget(button(tx('Kaydet','Save'),self.accept,'primary')); root.addLayout(footer)
        self.list.currentRowChanged.connect(self.update_actions); self.candidates.currentIndexChanged.connect(lambda _:self.add_btn.setEnabled(bool(self.candidates.currentData())))
        self.refresh()

    def update_actions(self,*_):
        i=self.list.currentRow(); valid=0<=i<len(self.books)
        self.up.setEnabled(valid and i>0); self.down.setEnabled(valid and i<len(self.books)-1); self.remove_btn.setEnabled(valid)

    def refresh(self):
        self.list.clear()
        for i,b in enumerate(self.books):
            item=QListWidgetItem(QIcon(cover_pixmap(b,QSize(28,42),self.app.theme)),f'{i+1}. {b.get("title", "")}\n{b.get("author", "")}')
            item.setSizeHint(QSize(0,56)); self.list.addItem(item)
        self.count.setText(txf('{0} kitap', '{0} books', len(self.books)))
        ids={b['id'] for b in self.books}; self.candidates.clear(); self.candidates.addItem(tx('Kitap seç…','Choose a book…'),None)
        for b in sorted(self.all_books,key=lambda b:str(b.get('title','')).casefold()):
            if b['id'] not in ids and b.get('reading_status')!='read':self.candidates.addItem(f'{b.get("title", "")} · {b.get("author", "")}',b['id'])
        self.add_btn.setEnabled(False); self.update_actions()

    def add_book(self):
        bid=self.candidates.currentData()
        book=next((b for b in self.all_books if b['id']==bid and b.get('reading_status')!='read'),None)
        if book and not any(b['id']==bid for b in self.books):
            self.books.append(book); self.refresh(); self.list.setCurrentRow(len(self.books)-1)

    def move(self,delta):
        i=self.list.currentRow(); j=i+delta
        if 0<=i<len(self.books) and 0<=j<len(self.books):self.books[i],self.books[j]=self.books[j],self.books[i]; self.refresh(); self.list.setCurrentRow(j)

    def remove(self):
        i=self.list.currentRow()
        if 0<=i<len(self.books):self.books.pop(i); self.refresh(); self.list.setCurrentRow(min(i,len(self.books)-1))

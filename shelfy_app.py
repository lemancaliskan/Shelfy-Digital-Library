"""Shelfy main window, navigation and library actions."""
import sys
from PySide6.QtCore import Qt, QSettings, QSize, QTimer
from PySide6.QtGui import QIcon, QShortcut, QKeySequence
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QScrollArea, QLabel, QTableWidgetItem, QStackedWidget, QDialog, QCheckBox, QMenu, QToolTip
from data_manager import JSONManager, filter_books, is_favorite, normalize
from theme import ROOT, stylesheet, apply_palette
from modern_ui import tx, text, label, button, combo, set_combo, ui_icon, with_icon, themed_scroll, divider, dialog_footer, confirm_delete, localized_notice
from book_card import BookCard, cover_pixmap, SLOT_WIDTH, GRID_GAP
from book_dialog import BookDialog
from library_view import build_sidebar, build_main_area
from translations import set_language, get_language

APP_VERSION = "3.1.5"
PAGE_SIZE = 48


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings('Shelfy', 'DigitalLibrary')
        self.theme = self.settings.value('theme', 'Light')
        if self.theme not in ('Light', 'Dark'):
            self.theme = 'Light'
        lang = self.settings.value('language', 'TR')
        set_language(lang if lang in ('TR', 'EN') else 'TR')
        self.view = self.settings.value('view', 'grid')
        self.view = self.view if self.view in ('grid', 'table') else 'grid'
        self.collections_expanded = str(self.settings.value('collections_expanded', 'false')).lower() in ('1', 'true', 'yes')
        self.db = JSONManager()
        self.db._load_data()
        self.scope = ('all', '')
        self.query = ''
        self.filters = {'category': '', 'subcategory': '', 'language': '', 'stock': '', 'status': ''}
        self.sort = 'sort_newest'
        self.page = 0
        self.cards = []
        self.columns = 0
        self.card_width = 0
        self.shown = []
        self._building = False
        self._closing = False
        self.filters_expanded = False
        self.setWindowIcon(QApplication.instance().windowIcon())
        self.setMinimumSize(920, 640)
        self.resize(1240, 820)
        geometry = self.settings.value('geometry')
        if geometry:
            try:
                self.restoreGeometry(geometry)
            except (TypeError, ValueError):
                pass
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(180)
        self.search_timer.timeout.connect(self.refresh)
        self.resize_timer = QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.setInterval(60)
        self.resize_timer.timeout.connect(self.reflow)
        self._shell = QStackedWidget(self)
        self._shell.setObjectName('canvas')
        self.setCentralWidget(self._shell)
        self._build_ui()
        for key, callback in [('Ctrl+N', self.add_book), ('Ctrl+F', lambda: self.search.setFocus()), ('Ctrl+L', self.create_list), ('Escape', self.clear_filters)]:
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(callback)

    def closeEvent(self, event):
        super().closeEvent(event)
        if not event.isAccepted():
            return
        self._closing = True
        self.search_timer.stop()
        self.resize_timer.stop()
        for shortcut in self.findChildren(QShortcut):
            shortcut.setEnabled(False)
        self.settings.setValue('geometry', self.saveGeometry())
        self.settings.setValue('collections_expanded', self.collections_expanded)
        self.settings.sync()

    def values(self, key, category=None):
        return sorted(
            {str(b.get(key)) for b in self.db.get_all_books() if b.get(key) and (not category or b.get('category') == category)},
            key=normalize
        )

    def _build_ui(self):
        """Create the persistent interface once; preferences update it in place."""
        self.search_timer.stop()
        self.resize_timer.stop()
        QToolTip.hideText()
        was_enabled = self.updatesEnabled()
        self.setUpdatesEnabled(False)
        try:
            self._build_contents()
            root = self._shell.currentWidget()
            def restore_scroll():
                if not self._closing and self._shell.currentWidget() is root:
                    self.reflow()
                    (self.scroll if self.view == 'grid' else self.table).verticalScrollBar().setValue(0)
            QTimer.singleShot(0, restore_scroll)
        finally:
            self._building = False
            self.setUpdatesEnabled(was_enabled)

    def _build_contents(self):
        self._building = True
        self.setWindowTitle(text('app_title'))
        apply_palette(self.theme)
        self.setStyleSheet(stylesheet(self.theme))
        root = QWidget(self._shell)
        root.setObjectName('canvas')
        root.hide()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(build_sidebar(self))
        layout.addWidget(build_main_area(self), 1)
        self._shell.addWidget(root)
        self._shell.setCurrentWidget(root)
        self.cards = []
        self.columns = 0
        self._filter_columns = 0
        self._building = False
        self.rebuild_lists()
        self.refresh()
        self.reflow_filters()

    def _tiny_toggle_icon(self, expanded):
        suffix = 'dark' if self.theme == 'Dark' else 'light'
        return QIcon(str(ROOT/'assets'/f"toggle_{'up' if expanded else 'down'}_{suffix}.svg"))

    def toggle_filters(self, expanded):
        self.filters_expanded = bool(expanded)
        self.filter_panel.setVisible(self.filters_expanded)
        self.update_filter_toggle()
        self.resize_timer.start()

    def toggle_collections(self):
        self.collections_expanded = not self.collections_expanded
        self.settings.setValue('collections_expanded', self.collections_expanded)
        self.list_scroll.setVisible(self.collections_expanded and bool(self.db.get_custom_lists()))
        self.update_collections_toggle_icon()

    def update_collections_toggle_icon(self):
        self.collections_toggle.setIcon(self._tiny_toggle_icon(self.collections_expanded))
        self.collections_toggle.setIconSize(QSize(14, 14))
        self.collections_toggle.setToolTip(tx('Koleksiyonları kapat', 'Collapse collections') if self.collections_expanded else tx('Koleksiyonları aç', 'Expand collections'))

    def update_filter_toggle(self):
        active = sum(bool(v) for v in self.filters.values())
        caption = tx('Filtreler', 'Filters') + (f' ({active})' if active else '')
        self.filter_toggle.setText(caption)
        self.filter_toggle.setIcon(self._tiny_toggle_icon(self.filters_expanded))
        self.filter_toggle.setIconSize(QSize(14, 14))
        self.filter_toggle.setAccessibleName(caption)
        self.active_filter_label.setText(tx(f'{active} aktif filtre', f'{active} active filters') if active else '')
        self.active_filter_label.setVisible(bool(active))
        self.clear_active.setVisible(bool(active))

    def rebuild_lists(self):
        for k in list(self.nav):
            if k[0] == 'list':
                self.nav.pop(k)
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.deleteLater()
        books = self.db.get_all_books()
        for name in self.db.get_custom_lists():
            b = with_icon(
                button(name, lambda checked=False, n=name: self.select_scope('list', n), 'nav', name),
                'collection',
                self.theme
            )
            b.setCheckable(True)
            b.setFixedHeight(38)
            count = sum(name in x.get('lists', []) for x in books)
            suffix =f'  ·  {count}'
            b.setText(b.fontMetrics().elidedText(
                name,
                Qt.ElideRight,
                max(45, 140-b.fontMetrics().horizontalAdvance(suffix))
            )+suffix)
            self.list_layout.addWidget(b)
            self.nav[('list', name)] = b
        self.list_layout.addStretch()
        self.list_scroll.setMaximumHeight(min(150, 42*len(self.db.get_custom_lists())))
        self.list_scroll.setVisible(self.collections_expanded and bool(self.db.get_custom_lists()))

    def select_metric(self, key):
        # Counts represent the entire library, so reset all search/filter constraints.
        self.scope = (key, '')
        self.clear_filters()

    def select_scope(self, key, name=''):
        self.scope = (key, name)
        self.filters['status'] = ''
        self.filters['stock'] = ''
        self.page = 0
        self.refresh()

    def search_changed(self, value):
        if self._closing:
            return
        self.query = value
        self.page = 0
        self.search_timer.start()

    def sort_changed(self, *_):
        self.sort = self.sort_combo.currentData()
        self.page = 0
        self.refresh()

    def filter_changed(self, key):
        if self._building:
            return
        self.filters[key] = self.filter_widgets[key].currentData() or ''
        if key == 'category':
            self.filters['subcategory'] = ''
        self.page = 0
        self.refresh()

    def clear_filters(self):
        self.filters = {k: '' for k in self.filters}
        self.query = ''
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.page = 0
        self.refresh()

    def toggle_theme(self):
        self.theme = 'Dark' if self.theme == 'Light' else 'Light'
        self.settings.setValue('theme', self.theme)
        self.update_preferences_in_place()

    def toggle_language(self):
        set_language('EN' if get_language() == 'TR' else 'TR')
        self.settings.setValue('language', get_language())
        self.update_preferences_in_place()

    def update_footer(self):
        self.footer_brand.setText(tx('Shelfy Dijital Kütüphane', 'Shelfy Digital Library'))
        self.footer_version.setText(f"{tx('Sürüm', 'Version')} {APP_VERSION}")

    def update_preferences_in_place(self):
        """Do not rebuild, detach or show a window when changing preferences."""
        self.search_timer.stop()
        self.resize_timer.stop()
        QToolTip.hideText()
        was_enabled = self.updatesEnabled()
        self.setUpdatesEnabled(False)
        self._building = True
        try:
            self.setWindowTitle(text('app_title'))
            apply_palette(self.theme)
            self.setStyleSheet(stylesheet(self.theme))
            def tip(widget, value):
                widget.setToolTip(value)
                widget.setAccessibleName(value)
            def icon(widget, name, white=False):
                widget.setIcon(ui_icon(name, self.theme, white))
            self.library_label.setText(tx('KÜTÜPHANE', 'LIBRARY'))
            captions = {'all': tx('Tüm kitaplar', 'All books'), 'in_progress': text('in_progress'),
                      'unread': text('unread'), 'read': text('read'), 'favorites': tx('Favoriler', 'Favorites'),
                      'borrowed': text('borrowed')}
            for (key, name), b in self.nav.items():
                if key == 'list':
                    icon(b, 'collection')
                else:
                    b.setText(captions[key])
                    icon(b, key)
            self.collections_toggle.setText(tx('KOLEKSİYONLAR', 'COLLECTIONS'))
            self.update_collections_toggle_icon()
            icon(self.collection_add, 'plus')
            tip(self.collection_add, tx('Yeni koleksiyon (Ctrl+L)', 'New collection (Ctrl+L)'))
            icon(self.theme_btn, 'sun' if self.theme == 'Dark' else 'moon')
            self.theme_btn.setAccessibleName(tx('Açık tema', 'Light theme') if self.theme == 'Dark' else tx('Koyu tema', 'Dark theme'))
            icon(self.lang_btn, 'language')
            self.lang_btn.setText('EN' if get_language() == 'TR' else 'TR')
            self.lang_btn.setAccessibleName(tx('English arayüz', 'Türkçe interface'))
            self.update_footer()
            self.add_btn.setText(text('add_book'))
            icon(self.add_btn, 'plus', True)
            tip(self.add_btn, tx('Kitap ekle (Ctrl+N)', 'Add book (Ctrl+N)'))
            self.metric_captions = {'all': tx('kitap', 'books'), 'in_progress': tx('okunuyor', 'reading'),
                                  'read': tx('okundu', 'read'), 'unread': tx('okunacak', 'to read')}
            for key, metric in self.metrics.items():
                icon(metric, key)
            self.search.setPlaceholderText(tx('Kütüphanende ara…', 'Search your library…'))
            self.search_action.setIcon(ui_icon('search', self.theme))
            self.search.setAccessibleName(text('search_placeholder'))
            self.search.setToolTip(tx(
                'Kitap, yazar, ISBN, yayınevi (Ctrl+F)',
                'Title, author, ISBN, publisher (Ctrl+F)'
            ))
            self.sort_combo.blockSignals(True)
            try:
                for i in range(self.sort_combo.count()):
                    self.sort_combo.setItemText(i, text(self.sort_combo.itemData(i)))
            finally:
                self.sort_combo.blockSignals(False)
            self.sort_combo.setAccessibleName(text('sort_by'))
            tip(self.filter_toggle, tx('Filtreleri aç/kapat', 'Expand or collapse filters'))
            icon(self.grid_btn, 'grid')
            tip(self.grid_btn, tx('Kapak görünümü', 'Cover view'))
            icon(self.table_btn, 'table')
            tip(self.table_btn, tx('Tablo görünümü', 'Table view'))
            for key, name in [('category', text('category')), ('subcategory', tx('Alt kategori', 'Subcategory')),
                             ('language', tx('Dil', 'Language')), ('stock', tx('Sahiplik', 'Ownership')),
                             ('status', tx('Okuma durumu', 'Reading status'))]:
                self.filter_labels[key].setText(name)
                self.filter_widgets[key].setAccessibleName(name)
            for b in (self.filter_clear, self.clear_active):
                b.setText(tx('Temizle', 'Clear'))
            self.list_delete.setText(tx('Listeyi sil', 'Delete list'))
            self.table.setHorizontalHeaderLabels([tx('Kitap', 'Book'), tx('Yazar', 'Author'), tx('Kategori', 'Category'), tx('Durum', 'Status'), tx('Dil', 'Language'), tx('Sahiplik', 'Ownership')])
            self.empty_emblem.setPixmap(ui_icon('in_progress', self.theme).pixmap(QSize(42, 42)))
            tip(self.prev, tx('Önceki sayfa', 'Previous page'))
            tip(self.next, tx('Sonraki sayfa', 'Next page'))
            for card in self.cards:
                card.update_preferences(self.theme)
            self._building = False
            self.refresh(reuse_cards=True)
        finally:
            self._building = False
            self.setUpdatesEnabled(was_enabled)
            QToolTip.hideText()
        self.resize_timer.start()

    def set_view(self, view):
        self.view = view
        self.settings.setValue('view', view)
        self.render()

    def update_filters(self, books):
        for key, w in self.filter_widgets.items():
            w.blockSignals(True)
            w.clear()
            w.addItem(text('all'), '')
            if key == 'stock':
                choices = [(text('available'), 'available'), (text('borrowed'), 'borrowed')]
            elif key == 'status':
                choices = [(text(k), k) for k in ('unread', 'in_progress', 'read')]
            else:
                values = {str(b.get(key)) for b in books if b.get(key) and (key != 'subcategory' or not self.filters['category'] or b.get('category') == self.filters['category'])}
                choices = [(v, v) for v in sorted(values, key=normalize)]
            for n, v in choices:
                w.addItem(n, v)
            if w.findData(self.filters[key]) < 0:
                self.filters[key] = ''
            set_combo(w, self.filters[key])
            w.blockSignals(False)
        self.update_filter_toggle()

    def refresh(self, reuse_cards=False):
        if self._closing or self._building:
            return
        books = self.db.get_books_for_display()
        self.total = len(books)
        self.update_filters(books)
        for k, l in self.metrics.items():
            count = len(books) if k == 'all' else sum(b.get('reading_status', 'unread') == k for b in books)
            caption = self.metric_captions[k]
            if k == 'all' and get_language() == 'EN' and count == 1:
                caption = 'book'
            l.setText(f'{count} {caption}')
            l.setAccessibleName(l.text())
            l.setChecked(self.scope == (k, ''))
            l.ensurePolished()
            l.setFixedWidth(max(
                l.sizeHint().width(),
                l.fontMetrics().horizontalAdvance(l.text()) + l.iconSize().width() + 20
            ))
        for (kind, name), nav in self.nav.items():
            if kind == 'list':
                suffix =f'  ·  {sum(name in b.get("lists",[]) for b in books)}'
                nav.setText(nav.fontMetrics().elidedText(
                    name,
                    Qt.ElideRight,
                    max(45, 140-nav.fontMetrics().horizontalAdvance(suffix))
                )+suffix)
        key, name = self.scope
        self.heading.setText(name if key == 'list' else {'all': tx('Kütüphanem', 'My library'), 'favorites': tx('Favoriler', 'Favorites'), 'borrowed': text('borrowed'), 'read': text('read'), 'unread': text('unread'), 'in_progress': text('in_progress')}[key])
        self.list_delete.setVisible(key == 'list')
        for k, b in self.nav.items():
            b.setChecked(k == self.scope)
        self.results = filter_books(
            books, scope=self.scope, query=self.query,
            filters=self.filters, sort_by=self.sort,
        )
        self.page = min(self.page, max(0, (len(self.results)-1) // PAGE_SIZE))
        self.render(reuse_cards=reuse_cards)

    def favorite_action_text(self, book):
        return tx('Favoriden çıkar', 'Remove from favorites') if is_favorite(book) else tx('Favoriye ekle', 'Add to favorites')

    def render(self, reuse_cards=False):
        self.grid_btn.setChecked(self.view == 'grid')
        self.table_btn.setChecked(self.view == 'table')
        n = len(self.results)
        start = self.page*PAGE_SIZE
        self.shown = self.results[start: start+PAGE_SIZE]
        self.count.setText(tx(f'{n} kitap',f'{n} book' if n == 1 else f'{n} books'))
        self.page_info.setText(tx(
            f'{start+1}–{start+len(self.shown)} / {n} kitap',
            f'{start+1}–{start+len(self.shown)} / {n} books'
        ) if n else '0')
        self.prev.setEnabled(self.page > 0)
        self.next.setEnabled(start+PAGE_SIZE < n)
        self.prev.setVisible(n > PAGE_SIZE)
        self.next.setVisible(n > PAGE_SIZE)
        self.page_info.setVisible(n > PAGE_SIZE)
        if not n:
            self.clear_cards()
            self.stack.setCurrentIndex(2)
            self.empty_title.setText(tx('İlk kitabını ekle', 'Add your first book') if not self.total else tx('Burada henüz kitap yok', 'No books here yet'))
            self.empty_text.setText(tx('Kütüphaneni kendi kitaplarınla oluştur.', 'Build your library with your own books.') if not self.total else (tx(
                'Kitapların menüsünden bu koleksiyona kitap ekleyebilirsin.',
                'Add books to this collection from their action menus.'
            ) if self.scope[0] == 'list' and not self.query and not any(self.filters.values()) else tx('Aramayı veya filtreleri değiştirmeyi dene.', 'Try changing your search or filters.')))
            self.empty_btn.setText(text('add_book') if not self.total else tx('Tüm kitaplara dön', 'Back to all books'))
            return
        if self.view == 'grid':
            self.stack.setCurrentIndex(0)
            if reuse_cards and [c.book for c in self.cards] == self.shown:
                self.reflow()
                return
            self.clear_cards()
            self.cards = [BookCard(
                b,
                self.theme,
                self.open_book,
                self.book_menu,
                parent=self.grid_body
            ) for b in self.shown]
            self.columns = 0
            self.reflow()
            self.resize_timer.start()
            self.scroll.verticalScrollBar().setValue(0)
        else:
            self.clear_cards()
            offset = self.table.verticalScrollBar().value()
            selected = self.table.currentRow()
            self.stack.setCurrentIndex(1)
            self.table.setRowCount(len(self.shown))
            for r, b in enumerate(self.shown):
                vals = [b.get('title', ''), b.get('author', ''), b.get('category', ''), text(b.get('reading_status', 'unread')), b.get('language', ''), text('available' if b.get('owned', True) else 'borrowed')]
                for c, v in enumerate(vals):
                    item = QTableWidgetItem(str(v or '—'))
                    item.setToolTip(str(v or '—'))
                    if c == 0:
                        item.setIcon(QIcon(cover_pixmap(b, QSize(28, 40), self.theme)))
                    self.table.setItem(r, c, item)
            if reuse_cards:
                if 0 <= selected < len(self.shown):
                    self.table.selectRow(selected)
                self.table.verticalScrollBar().setValue(offset)

    def clear_cards(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.cards = []
        self.columns = 0
        self.card_width = 0
        self.grid_body.setMinimumHeight(0)

    def reflow_filters(self):
        if self._building or not hasattr(self, 'filter_layout'):
            return
        cols = 3 if self.width() < 1120 else 6
        if self._filter_columns == cols:
            return
        self._filter_columns = cols
        for i, cell in enumerate(self.filter_cells):
            self.filter_layout.removeWidget(cell)
            self.filter_layout.addWidget(cell, i // cols, i % cols)
        self.filter_layout.removeWidget(self.filter_clear)
        self.filter_layout.addWidget(self.filter_clear, 5 // cols, 5 % cols, Qt.AlignBottom)

    def reflow(self):
        if self._closing or self._building:
            return
        self.reflow_filters()
        if not hasattr(self, 'grid') or not self.cards or self.view != 'grid':
            return
        available = self.scroll.viewport().width()
        cols = max(1, (available+GRID_GAP) // (SLOT_WIDTH+GRID_GAP))
        width = max(150, min(205, (available-GRID_GAP*(cols-1)) // cols-16))
        if cols == self.columns and width == self.card_width:
            return
        self.columns = cols
        self.card_width = width
        for w in self.cards:
            self.grid.removeWidget(w)
            w.set_card_width(width)
        rows = (len(self.cards)+cols-1) // cols
        self.grid_body.setMinimumHeight(rows*self.cards[0].height()+max(0, rows-1)*GRID_GAP)
        for i, w in enumerate(self.cards):
            self.grid.addWidget(w, i // cols, i % cols)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'resize_timer') and not self._closing:
            self.resize_timer.start()

    def change_page(self, delta):
        self.page += delta
        self.refresh()

    def empty_action(self):
        if not self.total:
            self.add_book()
        else:
            self.scope = ('all', '')
            self.clear_filters()

    def operation(self, fn):
        try:
            return fn()
        except Exception as e:
            localized_notice(self, text('error'), str(e))
            return False

    def add_book(self):
        BookDialog(self).exec()

    def save_book(self, data, book_id=None):
        def save():
            if book_id:
                return self.db.update_book(book_id, data)
            return self.db.add_book(
                title=data['title'],
                author=data['author'],
                isbn=data['isbn'],
                year=data['year'],
                publisher=data['publisher'],
                category=data['category'],
                subcategory=data['subcategory'],
                language=data['language'],
                owned=data['owned'],
                reading_status=data['reading_status'],
                cover_path=data['cover']
            )
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = self.operation(save)
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self.refresh()
            self.statusBar().showMessage(tx('Kitap kaydedildi.', 'Book saved.'), 3000)
        return bool(ok)

    def favorite(self, book):
        lists = book.get('lists', [])
        current = is_favorite(book)
        if self.operation(lambda: self.db.update_book(
            book['id'],
            {'is_favorite': not current, 'lists': [x for x in lists if x != 'Favorilerim']}
        )):
            bar = self.scroll.verticalScrollBar()
            offset = bar.value()
            self.refresh()
            bar.setValue(offset)

    def open_selected(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.shown):
            self.open_book(self.shown[r])

    def table_menu(self, pos):
        row = self.table.rowAt(pos.y())
        if row < 0:
            return
        self.book_menu(self.shown[row], self.table.viewport().mapToGlobal(pos))

    def book_menu(self, b, pos):
        m = QMenu(self)
        m.addAction(tx('Detaylar', 'Details'), lambda: self.open_book(b))
        m.addAction(text('edit_book'), lambda: BookDialog(self, b).exec())
        m.addAction(self.favorite_action_text(b), lambda: self.favorite(b))
        m.addAction(text('manage_lists'), lambda: self.manage_lists(b))
        m.exec(pos)

    def open_book(self, book):
        dlg = QDialog(self)
        dlg.setWindowTitle(tx('Kitap detayları', 'Book details'))
        dlg.resize(620, 480)
        l = QVBoxLayout(dlg)
        l.setContentsMargins(24, 22, 24, 20)
        l.setSpacing(12)
        l.addWidget(label(tx('Kitap detayları', 'Book details'), 'dialogTitle'))
        l.addWidget(divider())
        row = QHBoxLayout()
        cover = QLabel()
        cover.setPixmap(cover_pixmap(book, QSize(146, 205), self.theme))
        row.addWidget(cover, 0, Qt.AlignTop)
        right = QVBoxLayout()
        right.addWidget(label(book.get('title', ''), 'headline', True))
        right.addWidget(button(
            book.get('author', ''),
            lambda: (dlg.accept(), self.author_from_book(book)),
            'quiet',
            tx('Yazara göre ara', 'Search by author')
        ))
        right.addWidget(label(text(book.get('reading_status', 'unread')), 'pill'), 0, Qt.AlignLeft)
        for k, name in [('category', tx('Kategori', 'Category')), ('subcategory', tx('Alt kategori', 'Subcategory')), ('language', tx('Dil', 'Language')), ('publisher', tx('Yayınevi', 'Publisher')), ('isbn', 'ISBN'), ('year', tx('Basım yılı', 'Year'))]:
            if book.get(k):
                if k in ('category', 'subcategory'):
                    right.addWidget(button(
                        f'{name}: {book[k]}',
                        lambda checked=False,
                        f=k: (dlg.accept(), self.filter_from_book(book, f)),
                        'quiet'
                    ))
                else:
                    right.addWidget(label(f'{name}: {book[k]}', '', True))
        right.addWidget(label(text('available' if book.get('owned', True) else 'borrowed'), 'muted'))
        right.addStretch()
        row.addLayout(right, 1)
        l.addLayout(row, 1)
        l.addWidget(divider())
        statusrow = QHBoxLayout()
        statusrow.addWidget(label(tx('Okuma durumu', 'Reading status'), 'muted'))
        st = combo([(text(k), k) for k in ('unread', 'in_progress', 'read')])
        set_combo(st, book.get('reading_status', 'unread'))
        statusrow.addWidget(st, 1)
        def status_save():
            if self.operation(lambda: self.db.update_book(book['id'], {'reading_status': st.currentData()})):
                dlg.accept()
                self.refresh()
        statusrow.addWidget(button(text('save'), status_save))
        l.addLayout(statusrow)
        actions = QHBoxLayout()
        actions.addWidget(button(
            text('edit_book'),
            lambda: (dlg.accept(), BookDialog(self, book).exec()),
            'primary'
        ))
        actions.addWidget(button(text('manage_lists'), lambda: (dlg.accept(), self.manage_lists(book))))
        actions.addWidget(button(self.favorite_action_text(book), lambda: (dlg.accept(), self.favorite(book))))
        l.addLayout(actions)
        foot = QHBoxLayout()
        foot.addWidget(button(tx('Sil', 'Delete'), lambda: self.delete_book(book, dlg), 'danger'))
        foot.addStretch()
        foot.addWidget(button(tx('Kapat', 'Close'), dlg.reject))
        l.addLayout(foot)
        dlg.exec()

    def author_from_book(self, book):
        self.scope = ('all', '')
        self.clear_filters()
        self.search.setText(book.get('author', ''))

    def filter_from_book(self, book, key):
        self.scope = ('all', '')
        self.clear_filters()
        self.filters['category'] = book.get('category', '')
        if key == 'subcategory':
            self.filters['subcategory'] = book.get('subcategory', '')
        self.refresh()

    def create_list(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(text('new_list_title'))
        dlg.resize(400, 180)
        l = QVBoxLayout(dlg)
        l.setContentsMargins(24, 22, 24, 20)
        l.setSpacing(12)
        l.addWidget(label(tx('Yeni koleksiyon', 'New collection'), 'dialogTitle'))
        field = QLineEdit()
        field.setPlaceholderText(tx('Örn. Tarih kitapları', 'e.g. History books'))
        field.setAccessibleName(text('list_name'))
        l.addWidget(field)
        l.addWidget(divider())
        l.addLayout(dialog_footer(text('cancel'), dlg.reject, text('save'), dlg.accept))
        field.setFocus()
        if not dlg.exec():
            return
        name = field.text().strip()
        if not name:
            return
        reserved = {'all', 'all_list', 'favorites', 'favorilerim', 'favoriler', 'tümü', 'tüm kitaplar', 'all books', '⭐ favorites', '⭐ favorilerim'}
        if normalize(name) in reserved or any(normalize(x) == normalize(name) for x in self.db.get_custom_lists()):
            localized_notice(
                self,
                text('warning'),
                tx('Bu liste adı kullanılıyor.', 'This list name is already in use.')
            )
            return
        if self.operation(lambda: (self.db.add_custom_list(name), True)[1]):
            self.collections_expanded = True
            self.settings.setValue('collections_expanded', True)
            self.rebuild_lists()
            self.update_collections_toggle_icon()
            self.select_scope('list', name)

    def delete_list(self):
        if self.scope[0] != 'list':
            return
        name = self.scope[1]
        if not confirm_delete(
            self,
            text('list_delete'),
            text('list_delete_confirm').format(selected=name),
            tx('Listeyi sil', 'Delete list')
        ):
            return
        if self.operation(lambda: (self.db.delete_custom_list(name), True)[1]):
            self.scope = ('all', '')
            self.rebuild_lists()
            self.refresh()

    def manage_lists(self, book):
        dlg = QDialog(self)
        dlg.setWindowTitle(text('manage_lists'))
        dlg.resize(440, 390)
        l = QVBoxLayout(dlg)
        l.setContentsMargins(24, 22, 24, 20)
        l.setSpacing(12)
        l.addWidget(label(tx('Koleksiyonları yönet', 'Manage collections'), 'dialogTitle'))
        l.addWidget(label(book.get('title', ''), 'section', True))
        l.addWidget(label(
            tx('Kitabın yer alacağı koleksiyonları seç.', 'Choose the collections for this book.'),
            'muted',
            True
        ))
        l.addWidget(divider())
        scroll = QScrollArea()
        panel = QWidget()
        themed_scroll(scroll, panel)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 4, 0)
        pl.setSpacing(7)
        checks = {}
        fav = QCheckBox(tx('Favoriler', 'Favorites'))
        fav.setObjectName('collectionCheck')
        fav.setChecked(is_favorite(book))
        pl.addWidget(fav)
        for name in self.db.get_custom_lists():
            w = QCheckBox(name)
            w.setObjectName('collectionCheck')
            w.setToolTip(name)
            w.setChecked(name in book.get('lists', []))
            checks[name] = w
            pl.addWidget(w)
        if not self.db.get_custom_lists():
            pl.addWidget(label(
                tx('Henüz koleksiyon yok. Sol menüden yeni koleksiyon oluşturabilirsin.', 'No collections yet. You can create one from the sidebar.'),
                'muted',
                True
            ))
        pl.addStretch()
        l.addWidget(scroll, 1)
        l.addWidget(divider())
        l.addLayout(dialog_footer(text('cancel'), dlg.reject, text('save'), dlg.accept))
        if dlg.exec():
            if self.operation(lambda: self.db.update_book(
                book['id'],
                {'is_favorite': fav.isChecked(), 'lists': [k for k, w in checks.items() if w.isChecked()]}
            )):
                self.refresh()

    def delete_book(self, book, dlg):
        if confirm_delete(
            dlg,
            text('delete_confirm'),
            text('book_delete_msg').format(title=book['title']),
            tx('Kitabı sil', 'Delete book')
        ):
            if self.operation(lambda: self.db.delete_book(book['id'])):
                dlg.accept()
                self.refresh()


def set_windows_app_id():
    """Give the desktop application an identity independent of Python."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        set_app_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        set_app_id.argtypes = [wintypes.LPCWSTR]
        set_app_id.restype = ctypes.c_long
        set_app_id("Shelfy.DigitalLibrary")


def application_icon():
    for filename in ("favicon.ico", "icon.png"):
        icon = QIcon(str(ROOT / "assets" / filename))
        if not icon.isNull() and not icon.pixmap(32, 32).isNull():
            return icon
    return QIcon()


def run():
    set_windows_app_id()
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setApplicationName('Shelfy')
    app.setOrganizationName('Shelfy')
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(True)
    app.setWindowIcon(application_icon())
    window = App()
    window.show()
    # Recover a window saved on a monitor that is no longer connected.
    if not any(screen.availableGeometry().intersects(window.frameGeometry()) for screen in app.screens()):
        screen = app.primaryScreen()
        if screen:
            window.showNormal()
            area = screen.availableGeometry()
            window.resize(min(1240, area.width()), min(820, area.height()))
            window.move(area.topLeft())
    return app.exec()

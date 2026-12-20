"""Dedicated local collection and series index pages."""
from tooltip_security import safe_tooltip
from translations import format_book_count
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout,
    QScrollArea, QLineEdit, QMenu, QProgressBar, QSizePolicy, QDialog, QListWidget, QListWidgetItem)
from modern_ui import txf, tx, label, button, with_icon, ui_icon, themed_scroll, exec_action_menu, dialog_footer, resize_dialog
from book_card import cover_pixmap
from organization import collection_groups, series_groups, organization_match
from refinement_widgets import CollectionDropButton
from library_features import search_key

PAGE_SIZE = 24


def series_summary(group):
    count, read, total = group['count'], group['read'], group['total']
    parts = [txf('{0}/{1} kayıtlı kitap okundu', '{0}/{1} recorded books read', read, count)]
    parts.append(txf('Seri uzunluğu: {0}', 'Series length: {0}', total) if total else tx('Seri uzunluğu bilinmiyor', 'Series length unknown'))
    if group['state'] == 'complete':
        parts.append(tx('Belirtilen sıra numaralarının tamamı okundu', 'All declared numbered volumes read'))
    if group['missing']:
        nums = ', '.join(map(str, group['missing'][:12]))
        if len(group['missing']) > 12:
            nums += f' … (+{len(group["missing"])-12})'
        parts.append(txf('Eksik sıra kayıtları: {0}', 'Missing number records: {0}', nums))
    if group['inconsistent']:
        parts.append(tx('Sıra numarası belirtilen toplamı aşıyor', 'A number exceeds the declared total'))
    if group['next_book']:
        title = group['next_book'].get('title', '')
        parts.append(txf('Sıradaki kayıtlı kitap: {0}', 'Next recorded book: {0}', title))
    return '  ·  '.join(parts)


def rule_summary(rules):
    from collection_management_ui import filter_fields
    fields = dict(filter_fields())
    names = {'reading_status': fields.get('status'), 'ownership': fields.get('stock'),
             'series': tx('Seri', 'Series'), 'favorite': tx('Favori', 'Favorite'),
             'min_rating': tx('En az puan', 'Minimum rating')}
    values = {'read': tx('Okundu', 'Read'), 'unread': tx('Okunacak', 'To read'),
              'in_progress': tx('Okunuyor', 'Reading'), 'owned': tx('Sahip', 'Owned'),
              'wishlist': tx('İstek listesi', 'Wishlist'), 'borrowed_in': tx('Ödünç aldım', 'Borrowed'),
              'loaned_out': tx('Ödünç verdim', 'Loaned'), 'not_owned': tx('Sahip değil', 'Not owned'),
              'print': tx('Basılı kitap', 'Print'), 'ebook': tx('E-kitap', 'E-book'),
              'audio': tx('Sesli kitap', 'Audiobook'), 'unspecified': tx('Belirtilmedi', 'Not specified'), 'unknown': tx('Bilinmiyor', 'Unknown'),
              'short': tx('1–200 sayfa', '1–200 pages'), 'medium': tx('201–400 sayfa', '201–400 pages'),
              'long': tx('401+ sayfa', '401+ pages'), 'overdue': tx('Gecikmiş', 'Overdue')}
    parts = []
    for key, value in rules.items():
        caption = names.get(key) or fields.get(key) or key
        display = tx('Evet', 'Yes') if value is True else tx('Hayır', 'No') if value is False else str(value)
        if key in ('reading_status', 'ownership', 'format', 'pages', 'loan_due'):
            display = values.get(value, display)
        parts.append(f'{caption}: {display}')
    return '  ·  '.join(parts)


class OrganizationPage(QWidget):
    def __init__(self, app, kind):
        super().__init__(app)
        self.app, self.kind = app, kind
        self.mode, self.page = 'all', 0
        self.groups, self.cards = [], {}
        self.setObjectName('canvas')
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 14)
        root.setSpacing(12)
        top = QHBoxLayout()
        captions = QVBoxLayout()
        self.title = label('', 'heading')
        self.subtitle = label('', 'muted')
        captions.addWidget(self.title)
        captions.addWidget(self.subtitle)
        top.addLayout(captions, 1)
        self.add_btn = with_icon(button('', self.new_collection, 'primary'), 'plus', app.theme, True)
        self.add_btn.setFixedHeight(40)
        top.addWidget(self.add_btn)
        self.add_btn.setVisible(kind == 'collections')
        root.addLayout(top)
        self.search = QLineEdit(self)
        self.search.setObjectName('librarySearch')
        self.search.setFixedHeight(40)
        self.search.setClearButtonEnabled(True)
        self.search_icon = self.search.addAction(ui_icon('search', app.theme), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self.reset_page)
        root.addWidget(self.search)
        tabs = QHBoxLayout()
        tabs.setSpacing(8)
        self.tabs = {}
        for key, caption in self.tab_labels():
            tab = button(caption, lambda checked=False, k=key: self.set_mode(k), 'loanTab')
            tab.setCheckable(True)
            tab.setFixedHeight(46)
            tabs.addWidget(tab)
            self.tabs[key] = tab
        tabs.addStretch(1)
        root.addLayout(tabs)
        self.scroll = QScrollArea(self)
        self.body = QWidget(self.scroll)
        themed_scroll(self.scroll, self.body)
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(0, 2, 5, 6)
        self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignTop)
        root.addWidget(self.scroll, 1)
        pager = QHBoxLayout()
        self.prev = button('‹', lambda: self.change_page(-1), 'quiet')
        self.next = button('›', lambda: self.change_page(1), 'quiet')
        self.page_label = label('', 'muted')
        pager.addStretch(1)
        pager.addWidget(self.prev)
        pager.addWidget(self.page_label)
        pager.addWidget(self.next)
        pager.addStretch(1)
        root.addLayout(pager)
        self.update_preferences()

    def tab_labels(self):
        if self.kind == 'collections':
            return [('all', tx('Tümü', 'All')), ('list', tx('Manuel', 'Manual')), ('smart', tx('Akıllı', 'Smart'))]
        return [('all', tx('Tümü', 'All')), ('reading', tx('Devam eden', 'In progress')),
                ('read', tx('Okunan', 'Read')), ('unstarted', tx('Başlanmamış', 'Not started'))]

    def update_preferences(self):
        collection = self.kind == 'collections'
        self.title.setText(tx('Koleksiyonlar', 'Collections') if collection else tx('Seriler', 'Series'))
        prompt = tx('Koleksiyonlarda ara…', 'Search collections…') if collection else tx('Seri veya yazar ara…', 'Search series or authors…')
        self.search.setPlaceholderText(prompt)
        self.search.setAccessibleName(prompt)
        self.search_icon.setIcon(ui_icon('search', self.app.theme))
        self.add_btn.setText(tx('Yeni koleksiyon', 'New collection'))
        self.add_btn.setIcon(ui_icon('plus', self.app.theme, True))
        self.prev.setAccessibleName(tx('Önceki sayfa', 'Previous page'))
        self.next.setAccessibleName(tx('Sonraki sayfa', 'Next page'))
        for key, caption in self.tab_labels():
            self.tabs[key].setText(caption)
        self.render()

    def new_collection(self):
        menu = QMenu(self)
        menu.addAction(tx('Manuel koleksiyon', 'Manual collection'), self.app.create_list)
        menu.addAction(tx('Akıllı koleksiyon', 'Smart collection'), self.app.create_smart_collection)
        exec_action_menu(menu, self.add_btn)

    def refresh(self, books=None):
        if books is None:
            books = self.app.db.get_books_for_display()
        if self.kind == 'collections':
            self.groups = collection_groups(books, self.app.db.get_custom_lists(), self.app.db.get_smart_collections())
        else:
            self.groups = series_groups(books, self.app.db.get_series_lengths())
        self.render()

    def set_mode(self, mode):
        self.mode = mode
        self.reset_page()

    def reset_page(self, *_):
        self.page = 0
        self.render()
        self.scroll.verticalScrollBar().setValue(0)

    def change_page(self, delta):
        self.page += delta
        self.render()
        self.scroll.verticalScrollBar().setValue(0)

    def filtered(self):
        def matches(group):
            state = group.get('kind', group.get('state'))
            return (self.mode == 'all' or self.mode == state or (self.mode == 'read' and state in ('complete', 'recorded_read'))) and organization_match(group, self.search.text())
        return [g for g in self.groups if matches(g)]

    def render(self):
        for key, tab in self.tabs.items():
            tab.setChecked(key == self.mode)
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.cards = {}
        groups = self.filtered()
        count = len(self.groups)
        if self.kind == 'collections':
            self.subtitle.setText(txf('{0} koleksiyon', '{0} collections', count))
        else:
            n = sum(g['count'] for g in self.groups)
            self.subtitle.setText(txf('{0} seri · {1} kayıtlı kitap', '{0} series · {1} recorded books', count, n))
        pages = max(1, (len(groups)+PAGE_SIZE-1)//PAGE_SIZE)
        self.page = max(0, min(self.page, pages-1))
        self.prev.setEnabled(self.page > 0)
        self.next.setEnabled(self.page+1 < pages)
        self.page_label.setText(f'{self.page+1} / {pages}')
        for w in (self.prev, self.next, self.page_label):
            w.setVisible(pages > 1)
        if not groups:
            message = (tx('Henüz koleksiyon yok. Yeni bir koleksiyon oluşturabilirsin.', 'No collections yet. Create a collection.') if self.kind == 'collections' else tx('Henüz seri yok. Kitaplarına seri adı ve sıra numarası ekleyebilirsin.', 'No series yet. Add series names and numbers to your books.')) if not self.groups else tx('Eşleşen sonuç yok.', 'No matching results.')
            self.grid.addWidget(label(message, 'muted', True), 0, 0)
            return
        # One card per row gives long series names/rules room even at minimum window size.
        row = 0
        prior = None
        for group in groups[self.page*PAGE_SIZE:(self.page+1)*PAGE_SIZE]:
            if self.kind == 'collections' and self.mode == 'all' and group['kind'] != prior:
                prior = group['kind']
                self.grid.addWidget(label(tx('MANUEL KOLEKSİYONLAR', 'MANUAL COLLECTIONS') if prior == 'list' else tx('AKILLI KOLEKSİYONLAR', 'SMART COLLECTIONS'), 'eyebrow'), row, 0)
                row += 1
            self.grid.addWidget(self.make_card(group), row, 0)
            row += 1
        self.grid.setColumnStretch(0, 1)

    def make_card(self, group):
        frame = QFrame(self.body)
        frame.setObjectName('organizationCard')
        row = QHBoxLayout(frame)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(14)
        collection = self.kind == 'collections'
        books = group['books']
        covers = QWidget(frame)
        strip = QHBoxLayout(covers)
        strip.setContentsMargins(0, 0, 0, 0)
        strip.setSpacing(4)
        for book in books[:3]:
            cover = label()
            cover.setFixedSize(42, 60)
            cover.setAlignment(Qt.AlignCenter)
            cover.setPixmap(cover_pixmap(book, QSize(42,60), self.app.theme))
            strip.addWidget(cover)
        if not books:
            emblem = label()
            emblem.setFixedSize(42,60)
            emblem.setAlignment(Qt.AlignCenter)
            emblem.setPixmap(ui_icon('collection' if group['kind'] == 'list' else 'filter', self.app.theme).pixmap(QSize(30,30)))
            strip.addWidget(emblem)
        strip.addStretch(1)
        covers.setFixedWidth(134)
        row.addWidget(covers)
        info = QVBoxLayout()
        info.setSpacing(4)
        name = group['name']
        if collection and group['kind'] == 'list':
            title = CollectionDropButton(self.app, name)
            self.cards[('list', name)] = title
        else:
            title = button(name, lambda checked=False, g=group: self.open_group(g), 'organizationTitle')
            self.cards[(group.get('kind', 'series'), name)] = title
        title.setObjectName('organizationTitle')
        title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        title.setAccessibleName(name)
        title.setToolTip(safe_tooltip(name))
        info.addWidget(title)
        if collection:
            n = len(books)
            info.addWidget(label(format_book_count(n), 'muted'))
            if group['rules']:
                info.addWidget(label(rule_summary(group['rules']), 'muted', True))
        else:
            if group['authors']:
                info.addWidget(label(', '.join(group['authors']), 'muted', True))
            info.addWidget(label(series_summary(group), 'muted', True))
            progress = QProgressBar(frame)
            progress.setObjectName('readingProgress')
            progress.setRange(0, group['count'])
            progress.setValue(group['read'])
            progress.setTextVisible(False)
            progress.setFixedHeight(6)
            progress.setAccessibleName(tx('Kayıtlı kitapların okuma ilerlemesi', 'Reading progress of recorded books'))
            info.addWidget(progress)
        row.addLayout(info, 1)
        menu = with_icon(button('', role='quiet', tip=tx('İşlemler', 'Actions')), 'more', self.app.theme)
        menu.setFixedSize(34,34)
        menu.clicked.connect(lambda checked=False, g=group, anchor=menu: self.group_menu(g, anchor))
        row.addWidget(menu, 0, Qt.AlignTop)
        return frame

    def open_group(self, group):
        self.app.select_scope(group.get('kind', 'series'), group['name'])

    def group_menu(self, group, anchor):
        if self.kind == 'series':
            self.app.series_menu(group['name'], anchor)
            return
        name, kind = group['name'], group['kind']
        menu = QMenu(self)
        menu.addAction(tx('Aç', 'Open'), lambda: self.open_group(group))
        if kind == 'list':
            menu.addAction(tx('Mevcut kitap ekle', 'Add existing books'), lambda: self.app.pick_collection_books(name))
            menu.addAction(tx('Yeniden adlandır', 'Rename'), lambda: self.app.rename_collection(name))
            names = self.app.db.get_custom_lists()
            up = menu.addAction(tx('Yukarı taşı', 'Move up'), lambda: self.app.move_collection(name, -1))
            down = menu.addAction(tx('Aşağı taşı', 'Move down'), lambda: self.app.move_collection(name, 1))
            up.setEnabled(name in names and names.index(name)>0)
            down.setEnabled(name in names and names.index(name)<len(names)-1)
        else:
            menu.addAction(tx('Kuralları düzenle', 'Edit rules'), lambda: self.app.smart_collection_dialog({'name':name,'rules':group['rules']}))
        menu.addSeparator()
        menu.addAction(tx('Koleksiyonu sil', 'Delete collection'), lambda: self.app.delete_collection(kind, name))
        exec_action_menu(menu, anchor)


class ExistingBooksDialog(QDialog):
    """Select existing books without creating copies or altering other memberships."""
    def __init__(self, app, name):
        super().__init__(app)
        self.setWindowTitle(tx('Koleksiyona kitap ekle', 'Add books to collection'))
        resize_dialog(self, 520, 470)
        self.selected_ids = []
        root = QVBoxLayout(self)
        root.addWidget(label(name, 'dialogTitle', True))
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(tx('Kitap veya yazar ara…', 'Search book or author…'))
        root.addWidget(self.search)
        self.list = QListWidget(self)
        for book in app.db.get_all_books():
            if name in book.get('lists', []):
                continue
            item = QListWidgetItem(f"{book.get('title','')}  ·  {book.get('author','')}", self.list)
            item.setData(Qt.UserRole, book['id'])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
        root.addWidget(self.list, 1)
        self.search.textChanged.connect(self.filter)
        root.addLayout(dialog_footer(tx('İptal', 'Cancel'), self.reject, tx('Ekle', 'Add'), self.save))

    def filter(self, query):
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(not all(t in search_key(item.text()) for t in search_key(query).split()))

    def save(self):
        self.selected_ids = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.Checked]
        if self.selected_ids:
            self.accept()

"""On-demand local discovery. No edits are performed by this dialog."""
from tooltip_security import safe_tooltip
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem, QHeaderView
from translations import format_ui_integer, format_ui_decimal
from modern_ui import tx, txf, text, label, button, combo, resize_dialog
from library_intelligence import (recommendations, related_books, earlier_unread,
                                  reading_profile, collection_suggestions, series_context)


MODES = {
    'next': ('Okuma önerileri', 'Reading recommendations'),
    'earlier': ('Önce eklenen okunmamış kitaplar', 'Earlier catalogued unread books'),
    'series': ('Seri analizi', 'Series analysis'),
    'profile': ('Okuma profili', 'Reading profile'),
    'collections': ('Koleksiyon önerileri', 'Collection suggestions'),
    'related': ('Benzer kitaplar', 'Similar books'),
}
REASONS = {
    'author': ('Yazar', 'Author'), 'category': ('Kategori','Category'),
    'subcategory': ('Alt kategori','Subcategory'), 'tag': ('Etiket','Tag'),
    'series': ('Seri','Series'), 'queue': ('Okuma kuyruğu','Reading queue'),
    'series_order': ('Seri sırası','Series order'),
    'catalog_order': ('Katalog sırası','Catalog order'),
}


class IntelligenceDialog(QDialog):
    PAGE_SIZE = 50

    def __init__(self, app, anchor=None):
        super().__init__(app)
        self.app = app
        self.anchor = anchor
        self.chosen = None
        self.setWindowTitle(tx('Kütüphane keşfi','Library intelligence'))
        resize_dialog(self, 750, 540)
        root = QVBoxLayout(self)
        root.setContentsMargins(20,18,20,16)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        root.addWidget(label(tx('Öneriler yalnızca kayıtlı kitap bilgilerine dayanır. Otomatik değişiklik yapılmaz.',
                                'Suggestions use only recorded book data. Nothing is changed automatically.'), 'muted', True))
        modes = [(tx(*v), k) for k,v in MODES.items() if k != 'related' or anchor is not None]
        self.mode = combo(modes)
        self.mode.setAccessibleName(self.windowTitle())
        if anchor is not None:
            self.mode.setCurrentIndex(self.mode.findData('related'))
        root.addWidget(self.mode)
        self.hint = label('', 'muted', True)
        root.addWidget(self.hint)
        self.tree = QTreeWidget(self)
        self.tree.setAccessibleName(tx("Arama sonuçları", "Search results"))
        self.tree.setHeaderLabels([tx('Kitap','Book'), tx('Yazar','Author'), tx('Ayrıntı','Details')])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.tree,1)
        footer = QHBoxLayout()
        self.action = button(tx('Detaylar','Details'), self.choose, 'primary')
        self.prev = button(tx('Önceki','Previous'), lambda: self.change_page(-1))
        self.next = button(tx('Sonraki','Next'), lambda: self.change_page(1))
        self.range = label('', 'muted')
        for w in (self.action, self.prev, self.next, self.range): footer.addWidget(w)
        footer.addStretch()
        footer.addWidget(button(tx('Kapat','Close'), self.reject))
        root.addLayout(footer)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.tree.currentItemChanged.connect(self.update_actions)
        self.tree.itemActivated.connect(lambda *_: self.choose())
        self.refresh()
        self.setTabOrder(self.mode, self.tree)
        self.setTabOrder(self.tree, self.action)
        self.setTabOrder(self.action, self.prev)
        self.setTabOrder(self.prev, self.next)

    def refresh(self, *_):
        books = self.app.db.get_books_for_display()
        self.by_id = {b['id']:b for b in books}
        mode = self.mode.currentData()
        lengths = self.app.db.get_series_lengths() if mode in ('next','series') else {}
        self.rows = []
        self.hint.setText('')
        def book_row(id_, reasons):
            b = self.by_id[id_]
            self.rows.append((str(b.get('title') or '—'),str(b.get('author') or '—'),reasons,('book',id_)))
        if mode in ('next','related'):
            if mode == 'next':
                rows = recommendations(books,lengths)
                self.hint.setText(tx('Kuyruk, seri sırası ve beğenilen kitaplar önceliklidir.', 'Queue, series order and liked books take priority.'))
            else:
                rows = related_books(books,self.anchor)
                self.hint.setText(str(self.anchor.get('title') or '—'))
            for r in rows: book_row(r['id'], ' · '.join(tx(*REASONS[x]) for x in r['reasons']))
        elif mode == 'earlier':
            self.hint.setText(tx('Katalog sırası kullanılır; eklenme tarihi varsayılmaz.', 'Catalog order is used; acquisition dates are not assumed.'))
            for id_ in earlier_unread(books): book_row(id_,tx(*REASONS['catalog_order']))
        elif mode == 'series':
            self.hint.setText(tx('Eksik numaralar yalnızca katalogdaki boşlukları gösterir.', 'Missing numbers indicate gaps in the catalog only.'))
            for group in sorted(series_context(books,lengths).values(),key=lambda g:g['name'].casefold()):
                id_ = group['next_id']
                gaps = group['gaps']
                desc = ', '.join(str(n) for n in gaps[:20]) + (f" … ({group['gap_count']})" if group['gap_count']>20 else '') if gaps else '—'
                if group['uncertain']: desc += ' · '+tx('Sıra belirsiz','Order uncertain')
                self.rows.append((group['name'],str(self.by_id[id_].get('title') or '—') if id_ else '—',desc,('book',id_) if id_ else None))
        elif mode == 'profile':
            self.hint.setText(tx('Yalnızca okundu olarak işaretli kayıtlar sayılır.', 'Only records marked read are counted.'))
            profile = reading_profile(books)
            self.rows.append((text('read'),format_ui_integer(profile['read']),'',None))
            average = profile['average']
            self.rows.append((tx('Ortalama puan','Average rating'),f'{format_ui_decimal(average, 2)} / 5' if average is not None else '—',format_ui_integer(profile['rated']),None))
            for field in ('author','category'):
                for name,count in profile[field]: self.rows.append((tx(*REASONS[field]),name,format_ui_integer(count),None))
        elif mode == 'collections':
            for r in collection_suggestions(books,self.app.db.get_smart_collections()):
                self.rows.append((r['value'],tx(*REASONS[r['field']]),txf('{0} eşleşen kitap','{0} matching books',format_ui_integer(r['count'])),('collection',r['rules'])))
        self.tree.setHeaderLabels([tx('Kitap','Book'),tx('Yazar','Author'),tx('Ayrıntı','Details')] if mode in ('next','earlier','related') else
            [tx('Seri','Series'),tx('Sıradaki kitap','Next book'),tx('Eksik numaralar','Missing numbers')] if mode == 'series' else
            [tx('Alan','Field'),tx('Ayrıntı','Details'),tx('Kitap','Book')])
        self.action.setText(tx('Düzenle','Manage') if mode == 'collections' else tx('Detaylar','Details'))
        self.page = 0
        self.render()

    def change_page(self, delta):
        self.page += delta
        self.render()

    def render(self):
        self.page = max(0,min(self.page,(len(self.rows)-1)//self.PAGE_SIZE))
        start = self.page*self.PAGE_SIZE
        end = min(len(self.rows),start+self.PAGE_SIZE)
        self.tree.clear()
        for a,b,c,action in self.rows[start:end]:
            item = QTreeWidgetItem(self.tree,[a,b,c])
            for i,value in enumerate((a,b,c)): item.setToolTip(i,safe_tooltip(value))
            item.setData(0,Qt.UserRole,action)
        self.range.setText(f'{format_ui_integer(start+1 if end else 0)}–{format_ui_integer(end)} / {format_ui_integer(len(self.rows))}')
        self.prev.setEnabled(start>0); self.next.setEnabled(end<len(self.rows))
        if not self.rows:
            QTreeWidgetItem(self.tree,[tx('Sonuç bulunamadı.','No results.'),'',''])
        self.update_actions()

    def update_actions(self,*_):
        item = self.tree.currentItem()
        self.action.setEnabled(bool(item and item.data(0,Qt.UserRole)))

    def choose(self):
        item = self.tree.currentItem()
        action = item.data(0,Qt.UserRole) if item else None
        if action:
            self.chosen = action
            self.accept()

"""On-device catalog review, with explicit confirmation for every bulk edit."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QTabWidget,
    QWidget, QTreeWidget, QTreeWidgetItem, QComboBox, QAbstractItemView)
from modern_ui import txf, tx, label, button, combo, confirm_delete, localized_notice, resize_dialog
from library_health import audit_library, metadata_values

ISSUES = {
    'invalid_isbn': ('Geçersiz ISBN', 'Invalid ISBN'),
    'variant_title': ('Benzer kitap adları', 'Similar book titles'),
    'reading_progress': ('Okuma durumu / ilerleme tutarsızlığı', 'Reading status / progress mismatch'),
    'cover': ('Kapak eksik', 'Missing cover'), 'author_missing': ('Yazar eksik', 'Missing author'),
    'number_missing': ('Seri sırası eksik', 'Missing series number'), 'series_missing': ('Seri adı eksik', 'Missing series name'),
    'number_range': ('Seri uzunluğunu aşan sıra', 'Number exceeds series length'),
    'duplicate_isbn': ('Aynı ISBN', 'Matching ISBN'), 'duplicate_title': ('Benzer kitap', 'Possible duplicate'),
    'duplicate_number': ('Aynı seri sırası', 'Repeated series number'),
    'variant_author': ('Benzer yazar adları', 'Similar author names'),
    'variant_category': ('Benzer kategoriler', 'Similar categories'),
    'variant_subcategory': ('Benzer alt kategoriler', 'Similar subcategories'),
    'variant_tag': ('Benzer etiketler', 'Similar tags'),
}


class LibraryHealthDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(tx('Kütüphane kontrolü', 'Library review'))
        resize_dialog(self, 740, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.addWidget(label(self.windowTitle(), 'dialogTitle'))
        self.tabs = QTabWidget(self)
        self.tabs.setObjectName('detailTabs')
        layout.addWidget(self.tabs, 1)
        report = QWidget(self.tabs)
        col = QVBoxLayout(report)
        col.addWidget(label(tx('Olası sorunlar. Benzer kayıtlar farklı baskılar olabilir; hiçbir şey otomatik değiştirilmez.',
            'Possible issues. Similar records may be different editions; nothing is changed automatically.'), 'muted', True))
        self.summary = label('', 'muted')
        col.addWidget(self.summary)
        self.kind = combo([(tx('Tümü', 'All'), '')] + [(tx(*names), key) for key, names in ISSUES.items()])
        col.addWidget(self.kind)
        self.tree = QTreeWidget(report)
        self.tree.setAccessibleName(tx("Kontrol sonuçları", "Review results"))
        self.kind.setAccessibleName(tx("Kütüphane kontrolü", "Library review"))
        self.tree.setHeaderLabels([tx('Kontrol / kitap', 'Check / book'), tx('Ayrıntı', 'Details')])
        self.tree.setAlternatingRowColors(True)
        self.tree.setColumnWidth(0, 310)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        col.addWidget(self.tree, 1)
        row = QHBoxLayout()
        self.edit = button(tx('Kitabı düzenle', 'Edit book'), self.edit_selected)
        self.edit.setEnabled(False)
        row.addWidget(self.edit)
        row.addStretch()
        row.addWidget(button(tx('Yenile', 'Refresh'), self.refresh))
        col.addLayout(row)
        self.tree.currentItemChanged.connect(lambda item, _: self.edit.setEnabled(bool(item and item.data(0, Qt.UserRole))))
        self.tree.itemDoubleClicked.connect(lambda *_: self.edit_selected())
        self.page = 0
        self.kind.currentIndexChanged.connect(self.reset_report)
        self.previous_page = button(tx('Önceki', 'Previous'), lambda: self.change_page(-1))
        self.next_page = button(tx('Sonraki', 'Next'), lambda: self.change_page(1))
        row.insertWidget(1, self.previous_page)
        row.insertWidget(2, self.next_page)
        self.tabs.addTab(report, tx('Kontrol sonuçları', 'Review results'))
        manage = QWidget(self.tabs)
        form_col = QVBoxLayout(manage)
        form_col.addWidget(label(tx('Toplu adlandırma', 'Bulk naming'), 'section'))
        form_col.addWidget(label(tx('Bir yazımı seç ve yeni veya mevcut bir adla değiştir. Yalnızca seçilen alan güncellenir; kitaplar birleştirilmez.',
            'Choose a spelling and replace it with a new or existing name. Only the selected field changes; books are not merged.'), 'muted', True))
        self.field = combo([(tx('Yazar', 'Author'), 'author'), (tx('Kategori', 'Category'), 'category'),
            (tx('Alt kategori', 'Subcategory'), 'subcategory'), (tx('Etiket', 'Tag'), 'tag')])
        self.source = combo([])
        self.target = combo([], True)
        self.target.setInsertPolicy(QComboBox.NoInsert)
        form = QFormLayout()
        form.addRow(tx('Alan', 'Field'), self.field)
        form.addRow(tx('Mevcut değer', 'Current value'), self.source)
        form.addRow(tx('Yeni değer', 'New value'), self.target)
        form_col.addLayout(form)
        self.preview = label('', 'muted', True)
        form_col.addWidget(self.preview)
        self.apply_button = button(tx('Değişikliği uygula', 'Apply change'), self.apply_merge, 'primary')
        form_col.addWidget(self.apply_button, 0, Qt.AlignLeft)
        form_col.addStretch(1)
        self.tabs.addTab(manage, tx('Toplu düzenleme', 'Bulk editing'))
        layout.addWidget(button(tx('Kapat', 'Close'), self.accept), 0, Qt.AlignRight)
        self.field.currentIndexChanged.connect(self.load_values)
        self.source.currentIndexChanged.connect(self.update_preview)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(200)
        self.preview_timer.timeout.connect(self.update_preview)
        self.target.currentTextChanged.connect(self.queue_preview)
        self.books = []
        self.issues = []
        self.refresh()

    def refresh(self):
        self.books = self.app.db.get_books_for_display()
        self.issues = audit_library(self.books, self.app.db.get_series_lengths())
        self.reset_report()
        self.load_values()

    def reset_report(self, *_):
        self.page = 0
        self.render_report()

    def change_page(self, delta):
        self.page += delta
        self.render_report()

    def render_report(self, *_):
        if not hasattr(self, 'issues'):
            return
        self.tree.clear()
        self.edit.setEnabled(False)
        by_id = {b['id']: b for b in self.books}
        selected = self.kind.currentData()
        issues = [i for i in self.issues if not selected or i['kind'] == selected]
        self.summary.setText(txf('{0} kontrol sonucu · {1} kitap', '{0} review results · {1} books', len(issues), len(self.books)))
        self.page = max(0, min(self.page, (len(issues)-1)//100))
        self.previous_page.setEnabled(self.page > 0)
        self.next_page.setEnabled((self.page+1)*100 < len(issues))
        if len(issues) > 100:
            self.summary.setText(self.summary.text() + f' · {self.page+1}/{(len(issues)+99)//100}')
        for issue in issues[self.page*100:(self.page+1)*100]:
            node = QTreeWidgetItem(self.tree, [tx(*ISSUES[issue['kind']]), issue['value']])
            for id_ in issue['ids']:
                b = by_id[id_]
                child = QTreeWidgetItem(node, [str(b.get('title') or '—'), str(b.get('author') or '—')])
                child.setData(0, Qt.UserRole, id_)
            if len(issue['ids']) == 1:
                node.setData(0, Qt.UserRole, issue['ids'][0])
        if not issues:
            QTreeWidgetItem(self.tree, [tx('Sonuç bulunamadı.', 'No results.'), ''])

    def edit_selected(self):
        item = self.tree.currentItem()
        id_ = item.data(0, Qt.UserRole) if item else None
        book = next((b for b in self.books if b['id'] == id_), None)
        if book:
            from reading_features import progress_issue
            issue_node = item.parent() or item
            if progress_issue(book) and issue_node.text(0) == tx(*ISSUES['reading_progress']):
                if book.get('reading_status') == 'read':
                    if confirm_delete(self, tx('İlerlemeyi düzelt', 'Correct progress'),
                        tx('Okundu kaydının sayfa ilerlemesi eşitlenecek. Okuma tarihleri ve sayfa geçmişi korunacak.',
                           'The completed book progress will be aligned. Reading dates and page history will be preserved.'), tx('Düzelt', 'Correct')):
                        if self.app.operation(lambda: self.app.db.update_book(id_, {'reading_update': {'reconcile': True}})):
                            self.app.refresh()
                            self.refresh()
                else:
                    self.app.open_reading(book)
                    self.refresh()
                return
            from book_dialog import BookDialog
            dlg = BookDialog(self.app, book)
            dlg.setParent(self, Qt.Dialog)
            dlg.exec()
            self.refresh()

    def load_values(self, *_):
        for w in (self.source, self.target): w.blockSignals(True)
        self.source.clear(); self.target.clear()
        self.source.addItem(tx('Seçin', 'Select'), None)
        self.target.addItem('')
        for value, count in metadata_values(self.books, self.field.currentData()):
            self.source.addItem(f'{value} · {count}', value)
            self.target.addItem(value)
        for w in (self.source, self.target): w.blockSignals(False)
        self.update_preview()

    def done(self, result):
        # A dismissed dialog may remain alive as a child of the main window.
        self.preview_timer.stop()
        super().done(result)

    def queue_preview(self, *_):
        self.expected = None
        self.apply_button.setEnabled(False)
        self.preview_timer.start()

    def update_preview(self, *_):
        # An immediate preview supersedes any queued preview.
        self.preview_timer.stop()
        self.expected = None
        source, target = self.source.currentData(), self.target.currentText().strip()
        if source and target and source != target:
            try:
                self.expected = self.app.db.preview_metadata_merge(self.field.currentData(), source, target)
            except OSError:
                self.apply_button.setEnabled(False)
                self.preview.setText(tx('Kütüphane dosyası okunamadı. Yenile ve tekrar dene.',
                                        'The library file could not be read. Refresh and try again.'))
                return
            except ValueError:
                pass
        self.apply_button.setEnabled(self.expected is not None)
        if self.expected:
            n, rules = self.expected
            self.preview.setText(txf('{0} kitap ve {1} akıllı koleksiyon kuralı güncellenecek. Silinen kitap kayıtlarına dokunulmaz.', '{0} books and {1} smart collection rules will change. Deleted records remain untouched.', n, rules))
        else:
            self.preview.setText(tx('Bir mevcut değer ve farklı bir hedef seç.', 'Select a current value and a different target.'))

    def apply_merge(self):
        if not self.expected:
            return
        source, target = self.source.currentData(), self.target.currentText().strip()
        if not confirm_delete(self, tx('Toplu değişikliği onayla', 'Confirm bulk change'),
            f'{source} → {target}\n{self.preview.text()}', tx('Uygula', 'Apply')):
            return
        result = self.app.operation(lambda: self.app.db.merge_metadata(self.field.currentData(), source, target, expected=self.expected))
        if result:
            self.app.refresh()
            self.refresh()
            localized_notice(self, tx('Tamamlandı', 'Completed'), tx('Seçilen kayıtlar güncellendi.', 'Selected records updated.'))

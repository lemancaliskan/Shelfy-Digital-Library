"""Collection management controls and reviewed CSV import."""
from pathlib import Path
from datetime import date
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QFileDialog)
from modern_ui import tx, text, label, button, combo, set_combo, dialog_footer, localized_notice, confirm_delete
from collection_features import OWNERSHIP, LOAN_STATES, ownership_of, loan_of, ownership_changes, returned_ownership, preview_catalog, export_catalog
from date_input import DateInput
from reading_features import FORMATS
from reading_ui import format_caption

SORT_KEYS = ('sort_newest', 'sort_oldest', 'sort_az', 'sort_za', 'sort_author', 'sort_rating', 'sort_pages', 'sort_due')


def ownership_caption(state):
    return {'owned': tx('Elimde', 'Owned'), 'wishlist': tx('İstek listesinde', 'Wishlist'),
            'borrowed_in': tx('Ödünç alındı', 'Borrowed in'), 'loaned_out': tx('Ödünç verildi', 'Lent out'), 'not_owned': tx('Elimde değil', 'Not owned')}[state]


def date_caption(value):
    if not value:
        return ''
    parsed = date.fromisoformat(value)
    return tx(f'{parsed.day:02d}.{parsed.month:02d}.{parsed.year:04d}', value)


def ownership_options():
    return [(ownership_caption(state), state) for state in OWNERSHIP]


def filter_fields():
    return [('category', text('category')), ('subcategory', tx('Alt kategori', 'Subcategory')),
            ('language', tx('Dil', 'Language')), ('stock', tx('Sahiplik', 'Ownership')),
            ('status', tx('Okuma durumu', 'Reading status')), ('author', tx('Yazar', 'Author')),
            ('format', tx('Format', 'Format')), ('rating', tx('Puan', 'Rating')),
            ('pages', tx('Sayfa sayısı', 'Page count')), ('loan_due', tx('İade durumu', 'Loan due')), ('tag', tx('Etiket', 'Tag'))]


def filter_options(key):
    if key == 'stock':
        return ownership_options()
    if key == 'format':
        return [(format_caption(value), value) for value in FORMATS]
    if key == 'rating':
        return [(tx('Puanlanmadı', 'Not rated'), '0')] + [(f'{n}/5', str(n)) for n in range(1, 6)]
    if key == 'pages':
        return [(tx('Bilinmiyor', 'Unknown'), 'unknown'), ('1–200', 'short'), ('201–400', 'medium'), ('401+', 'long')]
    if key == 'loan_due':
        return [(tx('İadesi geciken', 'Overdue'), 'overdue')]
    return None


class LoanDialog(QDialog):
    def __init__(self, parent, book):
        super().__init__(parent)
        self.book = book
        self.result_data = None
        self.setWindowTitle(tx('Sahiplik ve ödünç', 'Ownership and loans'))
        self.resize(480, 330)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(12)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        root.addWidget(label(book.get('title', ''), 'muted', True))
        self.state = combo(ownership_options())
        set_combo(self.state, ownership_of(book))
        form = QFormLayout()
        form.addRow(tx('Sahiplik', 'Ownership'), self.state)
        loan = loan_of(book)
        self.person = QLineEdit(loan['person'])
        self.person.setPlaceholderText(tx('İsteğe bağlı', 'Optional'))
        self.start = DateInput(loan['date'], parent.theme)
        self.due = DateInput(loan['due_date'], parent.theme, allow_future=True)
        form.addRow(tx('Kişi', 'Person'), self.person)
        form.addRow(tx('Ödünç tarihi', 'Loan date'), self.start)
        form.addRow(tx('İade tarihi', 'Due date'), self.due)
        root.addLayout(form)
        if ownership_of(book) in LOAN_STATES:
            returned = button(tx('İade alındı', 'Mark received back') if ownership_of(book) == 'loaned_out' else tx('İade edildi', 'Mark returned'), self.mark_returned, 'quiet')
            returned.setAutoDefault(False)
            root.addWidget(returned)
        root.addWidget(label(tx('Kişi ve tarih bilgileri isteğe bağlıdır.', 'Contact and dates are optional.'), 'muted', True))
        root.addStretch()
        root.addLayout(dialog_footer(tx('Vazgeç', 'Cancel'), self.reject, text('save'), self.save))
        self.state.currentIndexChanged.connect(self.state_changed)
        self.state_changed()

    def state_changed(self, *_):
        active = self.state.currentData() in LOAN_STATES
        for widget in (self.person, self.start, self.due):
            widget.setEnabled(active)

    def mark_returned(self):
        if confirm_delete(self, tx('İadeyi tamamla', 'Complete return'),
                          tx('Aktif ödünç bilgileri temizlenecek. Kitap ve okuma kayıtların korunacak.', 'Active loan details will be cleared. The book and reading records will be kept.'), tx('İadeyi tamamla', 'Complete return')):
            set_combo(self.state, returned_ownership(self.book))
            self.save()

    def save(self):
        state = self.state.currentData()
        changes = {'ownership': state, 'loan': {'person': self.person.text().strip(), 'date': self.start.date_text(), 'due_date': self.due.date_text()}}
        try:
            self.result_data = ownership_changes(self.book, changes)
        except ValueError as exc:
            localized_notice(self, text('warning'), str(exc))
            return
        self.accept()


class CatalogPreview(QDialog):
    def __init__(self, parent, accepted, issues):
        super().__init__(parent)
        self.setWindowTitle(tx('CSV içe aktarma', 'Import CSV'))
        self.resize(730, 480)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(12)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        root.addWidget(label(tx(f'{len(accepted)} kitap eklenecek · {len(issues)} satır atlanacak',
                                f'{len(accepted)} books to add · {len(issues)} rows skipped'), 'section'))
        root.addWidget(label(tx('Mevcut kitaplar değiştirilmeyecek. Hatalı ve mükerrer satırlar atlanır. CSV kapakları, notları, koleksiyonları veya okuma geçmişini içermez.',
                                'Existing books will not be modified. Invalid and duplicate rows are skipped. CSV does not contain covers, notes, collections or reading history.'), 'muted', True))
        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels([tx('Satır', 'Row'), tx('Kitap', 'Book'), tx('Durum', 'Status')])
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        # Prioritize issues; limit the rendered preview, not the import.
        rows = issues + [(line, book['title'], tx('Eklenecek', 'Ready')) for line, book in accepted]
        table.setRowCount(min(len(rows), 500))
        for i, row in enumerate(rows[:500]):
            for col, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                table.setItem(i, col, item)
        root.addWidget(table, 1)
        if len(rows) > 500:
            root.addWidget(label(tx('İlk 500 önizleme satırı gösteriliyor.', 'Showing the first 500 preview rows.'), 'muted'))
        footer = dialog_footer(tx('Vazgeç', 'Cancel'), self.reject, tx('Kitapları ekle', 'Import books'), self.accept)
        footer.itemAt(footer.count()-1).widget().setEnabled(bool(accepted))
        root.addLayout(footer)


def import_csv(parent):
    path, _ = QFileDialog.getOpenFileName(parent, tx('CSV seç', 'Choose CSV'), '', 'CSV (*.csv)')
    if not path:
        return
    preview = parent.operation(lambda: preview_catalog(path, parent.db.get_all_books()))
    if preview is False:
        return
    accepted, issues = preview
    if CatalogPreview(parent, accepted, issues).exec() == QDialog.DialogCode.Accepted:
        count = parent.operation(lambda: parent.db.import_catalog(path, accepted))
        if count:
            parent.refresh()
            parent.statusBar().showMessage(tx(f'{count} kitap eklendi.', f'{count} books imported.'), 5000)


def export_csv(parent):
    path, _ = QFileDialog.getSaveFileName(parent, tx('CSV dışa aktar', 'Export CSV'), 'Shelfy.csv', 'CSV (*.csv)')
    if not path:
        return
    if not path.lower().endswith('.csv'):
        path += '.csv'
        if Path(path).exists() and not confirm_delete(parent, tx('Dosya mevcut', 'File exists'), tx('Mevcut CSV değiştirilsin mi?', 'Replace the existing CSV?'), tx('Değiştir', 'Replace')):
            return
    if not confirm_delete(parent, tx('Kütüphaneyi dışa aktar', 'Export library'),
                          tx('CSV tüm kitapların katalog bilgilerini, puanlarını ve ödünç kişi bilgilerini içerir. Kapaklar ve okuma geçmişi dahil değildir.',
                             'CSV includes all books, ratings and loan contacts. Covers and reading history are not included.'), tx('Dışa aktar', 'Export')):
        return
    if parent.operation(lambda: export_catalog(path, parent.db.get_all_books())):
        parent.statusBar().showMessage(tx('CSV dışa aktarıldı.', 'CSV exported.'), 5000)

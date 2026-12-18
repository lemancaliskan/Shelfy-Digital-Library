"""Optional local journal and recovery tools; no network calls or file uploads."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QLineEdit, QAbstractItemView)
from modern_ui import tx, text, label, button, combo, divider, confirm_delete
from library_features import journal_entries, search_key


class JournalDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(tx('Notlar ve alıntılar', 'Notes & quotes'))
        self.resize(680, 560)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        row = QHBoxLayout()
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(tx('Not, alıntı veya kitap ara…', 'Search notes, quotes or books…'))
        self.search.setClearButtonEnabled(True)
        row.addWidget(self.search, 1)
        self.kind = combo([(text('all'), ''), (tx('Notlar', 'Notes'), 'notes'), (tx('Alıntılar', 'Quotes'), 'quotes')])
        row.addWidget(self.kind)
        root.addLayout(row)
        self.list = QListWidget(self)
        root.addWidget(self.list, 1)
        self.preview = QPlainTextEdit(self)
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText(tx('Bir kayıt seç.', 'Select an entry.'))
        root.addWidget(self.preview, 1)
        self.count = label('', 'muted')
        root.addWidget(self.count)
        root.addWidget(divider())
        row = QHBoxLayout()
        row.addStretch()
        self.open_btn = button(tx('Kitapta düzenle', 'Edit in book'), self.open_entry, 'primary')
        row.addWidget(self.open_btn)
        row.addWidget(button(tx('Kapat', 'Close'), self.accept))
        root.addLayout(row)
        self.search.textChanged.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.list.currentItemChanged.connect(self.show_entry)
        self.list.itemDoubleClicked.connect(lambda _: self.open_entry())
        self.refresh()

    def refresh(self, *_):
        self.books = {b['id']: b for b in self.app.db.get_books_for_display()}
        query = search_key(self.search.text())
        self.list.clear()
        self.rows = []
        for book in self.books.values():
            for kind, index, entry in journal_entries(book):
                if self.kind.currentData() and self.kind.currentData() != kind:
                    continue
                value = str(entry.get('text') or '')
                haystack = search_key(' '.join(str(x or '') for x in (value, book.get('title'), book.get('author'))))
                if not all(term in haystack for term in query.split()):
                    continue
                caption = tx('Not', 'Note') if kind == 'notes' else tx('Alıntı', 'Quote')
                snippet = ' '.join(value.split())
                page = entry.get('page')
                item = QListWidgetItem(f'{book.get("title", "")} · {caption}' + (f' · {tx("Sayfa", "Page")} {page}' if page else '') + f'\n{snippet[:110]}'+('…' if len(snippet)>110 else ''))
                self.rows.append((book['id'], kind, index, value))
                self.list.addItem(item)
        self.count.setText(tx(f'{len(self.rows)} kayıt', f'{len(self.rows)} entries'))
        if self.rows:
            self.list.setCurrentRow(0)
        self.show_entry()

    def show_entry(self, *_):
        index = self.list.currentRow()
        enabled = 0 <= index < len(getattr(self, 'rows', []))
        self.open_btn.setEnabled(enabled)
        self.preview.setPlainText(self.rows[index][3] if enabled else '')

    def open_entry(self):
        index = self.list.currentRow()
        if not 0 <= index < len(self.rows):
            return
        book_id, kind, entry_index, _ = self.rows[index]
        from book_details import BookDetails
        # The normal book editor owns the save operation and its unsaved-change protection.
        dialog = BookDetails(self.app, self.books[book_id])
        editor = dialog.notes if kind == 'notes' else dialog.quotes
        dialog.tabs.setCurrentWidget(editor)
        editor.items.setCurrentRow(entry_index)
        dialog.exec()
        if dialog.next_book is not None:
            self.app.open_book(dialog.next_book)
        dialog.deleteLater()
        self.refresh()


class DeletedBooksDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(tx('Silinen kitaplar', 'Deleted books'))
        self.resize(580, 460)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        root.addWidget(label(tx('Silinen kitapları tek tek veya topluca geri alabilirsin. Otomatik silme yok.',
                                'Recover deleted books individually or together. Nothing is automatically purged.'), 'muted', True))
        self.list = QListWidget(self)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        root.addWidget(self.list, 1)
        self.count = label('', 'muted')
        root.addWidget(self.count)
        row = QHBoxLayout()
        self.restore_btn = button(tx('Seçileni geri yükle', 'Restore selected'), lambda: self.restore(False), 'primary')
        self.all_btn = button(tx('Tümünü geri yükle', 'Restore all'), lambda: self.restore(True))
        self.forget_btn = button(tx('Kurtarma kaydını sil', 'Remove recovery entry'), self.forget, 'danger')
        for b in (self.restore_btn, self.all_btn, self.forget_btn):
            row.addWidget(b)
        root.addLayout(row)
        root.addWidget(label(tx('Kurtarma kaydını silmek önceki yedekleri ve kapak dosyalarını silmez.',
                                'Removing a recovery entry does not erase earlier backups or cover files.'), 'muted', True))
        root.addWidget(button(tx('Kapat', 'Close'), self.accept))
        self.list.itemSelectionChanged.connect(self.update_buttons)
        self.refresh()

    def refresh(self):
        self.books = self.app.db.get_deleted_books()
        self.list.clear()
        for book in self.books:
            item = QListWidgetItem(f'{book.get("title", "")} · {book.get("author", "")}')
            item.setData(Qt.ItemDataRole.UserRole, book['id'])
            self.list.addItem(item)
        self.count.setText(tx(f'{len(self.books)} silinen kitap', f'{len(self.books)} deleted books'))
        self.update_buttons()

    def selected_ids(self):
        return [item.data(Qt.ItemDataRole.UserRole) for item in self.list.selectedItems()]

    def update_buttons(self):
        selected = bool(self.selected_ids())
        self.restore_btn.setEnabled(selected)
        self.forget_btn.setEnabled(selected)
        self.all_btn.setEnabled(bool(self.books))

    def restore(self, all_books):
        ids = [b['id'] for b in self.books] if all_books else self.selected_ids()
        if ids and self.app.operation(lambda: self.app.db.restore_deleted(ids)):
            self.app.rebuild_lists()
            self.app.refresh()
            self.refresh()

    def forget(self):
        ids = self.selected_ids()
        if ids and confirm_delete(self, tx('Kurtarma kaydını sil', 'Remove recovery entry'),
                tx('Seçilen kitaplar artık bu ekrandan geri yüklenemez. Önceki yedekler etkilenmez. Devam edilsin mi?',
                   'Selected books can no longer be restored from this screen. Earlier backups are unaffected. Continue?'),
                tx('Kurtarma kaydını sil', 'Remove recovery entry')):
            if self.app.operation(lambda: self.app.db.forget_deleted(ids)):
                self.app.refresh()
                self.refresh()

"""Book details and personal reading journal."""
from copy import deepcopy
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QScrollArea,
    QWidget, QLabel, QTabWidget, QPlainTextEdit, QListWidget, QSpinBox, QMenu, QSizePolicy)
from collection_features import ownership_of, loan_of, LOAN_STATES, overdue
from collection_management_ui import ownership_caption, date_caption
from modern_ui import tx, text, label, button, combo, set_combo, themed_scroll, divider, dialog_footer, confirm_delete, with_icon, exec_action_menu
from book_card import cover_pixmap
from library_features import rating_of, series_books, tags_of
from rating_stars import StarRating
from reading_ui import ReadingEditor


class JournalEditor(QWidget):
    """Edit a list of notes or quotes; changes commit with the detail dialog."""
    def __init__(self, parent, entries, quotes=False):
        super().__init__(parent)
        self.quotes = quotes
        self.entries = [dict(x) if isinstance(x, dict) else {'text': str(x)} for x in deepcopy(entries if isinstance(entries, list) else [entries] if entries else [])]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 12, 2, 2)
        layout.setSpacing(8)
        layout.addWidget(label(tx('Kişisel alıntıların' if quotes else 'Kişisel notların', 'Your quotes' if quotes else 'Your notes'), 'section'))
        self.items = QListWidget()
        self.items.setAccessibleName(tx('Alıntılar' if quotes else 'Notlar', 'Quotes' if quotes else 'Notes'))
        layout.addWidget(self.items, 1)
        row = QHBoxLayout()
        row.addWidget(button(tx('Ekle', 'Add'), lambda: self.edit(-1), 'primary'))
        row.addWidget(button(tx('Düzenle', 'Edit'), lambda: self.edit(self.items.currentRow())))
        row.addWidget(button(tx('Kaldır', 'Remove'), self.remove, 'danger'))
        row.addStretch()
        layout.addLayout(row)
        self.items.itemDoubleClicked.connect(lambda _: self.edit(self.items.currentRow()))
        self.refresh()

    def refresh(self):
        self.items.clear()
        for entry in self.entries:
            value = ' '.join(str(entry.get('text', '')).split())
            page = entry.get('page')
            self.items.addItem((f'{tx("Sayfa", "Page")} {page} · ' if self.quotes and page else '') + (value[:150] + '…' if len(value) > 150 else value))
        for i, entry in enumerate(self.entries):
            self.items.item(i).setToolTip(str(entry.get('text', '')))

    def edit(self, index):
        if index >= len(self.entries):
            return
        old = self.entries[index] if index >= 0 else {}
        dlg = QDialog(self)
        dlg.setWindowTitle(tx('Alıntı' if self.quotes else 'Not', 'Quote' if self.quotes else 'Note'))
        dlg.resize(450, 320)
        layout = QVBoxLayout(dlg)
        value = QPlainTextEdit(str(old.get('text', '')))
        layout.addWidget(value, 1)
        page = QSpinBox()
        if self.quotes:
            page.setRange(0, 1000000)
            page.setSpecialValueText(tx('Belirtilmedi', 'Not specified'))
            page.setValue(int(old.get('page') or 0))
            form = QFormLayout()
            form.addRow(tx('Sayfa', 'Page'), page)
            layout.addLayout(form)
        layout.addLayout(dialog_footer(text('cancel'), dlg.reject, text('save'), dlg.accept))
        if dlg.exec() and value.toPlainText().strip():
            entry = dict(old, text=value.toPlainText().strip())
            if self.quotes:
                entry['page'] = page.value() or None
            if index < 0:
                self.entries.append(entry)
            else:
                self.entries[index] = entry
            self.refresh()

    def remove(self):
        index = self.items.currentRow()
        if index >= 0:
            self.entries.pop(index)
            self.refresh()


class BookDetails(QDialog):
    def __init__(self, parent, book):
        super().__init__(parent)
        self.app = parent
        self.book = book
        self.next_book = None
        self.setWindowTitle(tx('Kitap detayları', 'Book details'))
        self.resize(740, 650)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)
        hero = QHBoxLayout()
        hero.setSpacing(18)
        cover = QLabel()
        cover.setPixmap(cover_pixmap(book, QSize(120, 168), parent.theme))
        cover.setFixedSize(120, 168)
        cover.setAccessibleName(tx('Kitap kapağı', 'Book cover'))
        hero.addWidget(cover, 0, Qt.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(5)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title = label(book.get('title') or text('no_title'), 'detailTitle', True)
        title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        title.setToolTip(title.text())
        title_row.addWidget(title, 1)
        more = with_icon(button('', role='detailMore', tip=tx('Kitap işlemleri', 'Book actions')),
                         'more', parent.theme, size=18)
        more.setFixedSize(34, 32)
        more.setAutoDefault(False)
        menu = QMenu(more)
        for caption, callback in [(text('edit_book'), parent.edit_book),
                                  (text('manage_lists'), parent.manage_lists),
                                  (tx('Sahiplik ve ödünç', 'Ownership and loans'), parent.manage_loan),
                                  (parent.favorite_action_text(book), parent.favorite)]:
            menu.addAction(caption, lambda checked=False, fn=callback: self.navigate(fn, book))
        more.clicked.connect(lambda: exec_action_menu(menu, more))
        title_row.addWidget(more, 0, Qt.AlignTop)
        info.addLayout(title_row)
        author = str(book.get('author') or '')
        if author:
            author_link = button(author, lambda: self.navigate(parent.author_from_book, book), 'detailAuthor')
            author_link.setAutoDefault(False)
            author_link.setToolTip(author)
            author_link.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            info.addWidget(author_link)
        meta = ' · '.join([str(book[k]) for k in ('category', 'language', 'year') if book.get(k)]
                          + [ownership_caption(ownership_of(book))])
        info.addWidget(label(meta, 'muted', True))
        if ownership_of(book) in LOAN_STATES:
            loan = loan_of(book)
            parts = [loan['person']] if loan['person'] else []
            if loan['date']:
                parts.append(tx('Ödünç: ', 'Loan: ') + date_caption(loan['date']))
            if loan['due_date']:
                parts.append(tx('İade: ', 'Due: ') + date_caption(loan['due_date']))
            if overdue(book):
                parts.append(tx('Gecikti', 'Overdue'))
            if parts:
                info.addWidget(label(' · '.join(parts), 'muted', True))
        info.addSpacing(5)
        self.status = combo([(text(k), k) for k in ('unread', 'in_progress', 'read')])
        set_combo(self.status, book.get('reading_status', 'unread'))
        self.status.setMinimumWidth(140)
        self.status.setMaximumWidth(230)
        self.status.setAccessibleName(tx('Okuma durumu', 'Reading status'))
        self.rating = StarRating(rating_of(book), parent.theme, self)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(5)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.addRow(tx('Okuma durumu', 'Reading status'), self.status)
        form.addRow(tx('Puanım', 'My rating'), self.rating)
        info.addLayout(form)
        info.addStretch(1)
        hero.addLayout(info, 1)
        layout.addLayout(hero)
        tabs = QTabWidget()
        self.tabs = tabs
        tabs.setObjectName('detailTabs')
        tabs.setDocumentMode(True)
        tabs.tabBar().setExpanding(False)
        tabs.tabBar().setDrawBase(False)
        overview = QWidget()
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.NoFrame)
        themed_scroll(scroll, overview)
        body = QVBoxLayout(overview)
        body.setContentsMargins(2, 12, 8, 2)
        body.setSpacing(7)
        metadata = QHBoxLayout()
        metadata.setSpacing(8)
        for key, name in [('category', text('category')), ('subcategory', tx('Alt kategori', 'Subcategory'))]:
            if book.get(key):
                link = button(f'{name}: {book[key]}', lambda checked=False, k=key: self.navigate(parent.filter_from_book, book, k), 'detailAuthor')
                link.setAutoDefault(False)
                link.setToolTip(str(book[key]))
                link.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                metadata.addWidget(link)
        if metadata.count():
            body.addLayout(metadata)
        for key, name in [('publisher', tx('Yayınevi', 'Publisher')), ('isbn', 'ISBN')]:
            if book.get(key):
                body.addWidget(label(f'{name}: {book[key]}', 'muted', True))
        if book.get('series'):
            number = book.get('series_number')
            body.addWidget(label(tx('Seri: ', 'Series: ') + str(book['series']) + (f' · #{number}' if number else ''), 'section', True))
            related = series_books(parent.db.get_books_for_display(), book)
            for other in related:
                if other['id'] == book['id']:
                    continue
                n = other.get('series_number')
                link = button((f'{n}. ' if n else '') + str(other.get('title', '')), lambda checked=False, b=other: self.browse_to(b), 'detailAuthor')
                link.setAutoDefault(False)
                body.addWidget(link)
        if tags_of(book):
            body.addWidget(label(tx('Etiketler: ', 'Tags: ') + ' · '.join(tags_of(book)), 'muted', True))
        self.summary = QPlainTextEdit(str(book.get('summary') or ''))
        self.review = QPlainTextEdit(str(book.get('review') or ''))
        for name, placeholder, widget in [
            (tx('Özet', 'Summary'), tx('Kitabın konusunu kısaca anlat…', 'Summarize the book…'), self.summary),
            (tx('Kişisel değerlendirme', 'Personal review'), tx('Kitap hakkında ne düşündün?', 'What did you think of the book?'), self.review),
        ]:
            body.addWidget(label(name, 'detailSection'))
            widget.setAccessibleName(name)
            widget.setPlaceholderText(placeholder)
            widget.setMinimumHeight(82)
            body.addWidget(widget, 1)
        tabs.addTab(scroll, tx('Genel bakış', 'Overview'))
        self.reading_editor = ReadingEditor(self, book, self.status)
        reading_scroll = QScrollArea()
        themed_scroll(reading_scroll, self.reading_editor)
        self.reading_tab_index = tabs.addTab(reading_scroll, tx('Okuma', 'Reading'))
        self.notes = JournalEditor(self, book.get('notes'))
        self.quotes = JournalEditor(self, book.get('quotes'), True)
        tabs.addTab(self.notes, tx('Notlar', 'Notes'))
        tabs.addTab(self.quotes, tx('Alıntılar', 'Quotes'))
        layout.addWidget(tabs, 1)
        layout.addWidget(divider())
        foot = QHBoxLayout()
        delete = button(tx('Sil', 'Delete'), lambda: parent.delete_book(book, self) if self.can_leave() else None, 'detailDelete')
        delete.setAutoDefault(False)
        foot.addWidget(delete)
        from refinement_tools import adjacent_book
        for delta, caption in ((-1, tx('‹ Önceki', '‹ Previous')), (1, tx('Sonraki ›', 'Next ›'))):
            target = adjacent_book(getattr(parent, 'results', []), book['id'], delta)
            nav = button(caption, lambda checked=False, target=target: self.browse_to(target), 'quiet')
            nav.setAutoDefault(False)
            nav.setEnabled(target is not None)
            foot.addWidget(nav)
        foot.addLayout(dialog_footer(tx('Kapat', 'Close'), self.reject, text('save'), self.save))
        layout.addLayout(foot)
        self.initial = self.payload()

    def browse_to(self, target):
        if target is not None and self.can_leave():
            self.next_book = target
            self.accept()

    def payload(self):
        return {'reading_status': self.status.currentData(), 'rating': self.rating.value(), 'summary': self.summary.toPlainText(), 'review': self.review.toPlainText(), 'notes': deepcopy(self.notes.entries), 'quotes': deepcopy(self.quotes.entries), 'reading_update': self.reading_editor.payload()}

    def can_leave(self):
        return self.payload() == self.initial or confirm_delete(self, tx('Kaydedilmemiş değişiklikler', 'Unsaved changes'), tx('Değişiklikleri kaydetmeden çıkılsın mı?', 'Leave without saving changes?'), tx('Vazgeç', 'Discard changes'))

    def reject(self):
        if self.can_leave():
            super().reject()

    def navigate(self, callback, *args):
        if self.can_leave():
            self.accept()
            callback(*args)

    def save(self):
        if self.app.operation(lambda: self.app.db.update_book(self.book['id'], self.payload())):
            self.accept()
            self.app.refresh()

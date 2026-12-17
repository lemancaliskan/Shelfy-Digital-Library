"""Book creation and editing dialog."""
from pathlib import Path
from PySide6.QtCore import QSize
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout,
    QLabel, QLineEdit, QComboBox, QFileDialog, QScrollArea, QWidget, QFrame, QSizePolicy)
from modern_ui import tx, text, label, button, combo, set_combo, themed_scroll, divider, dialog_footer, localized_notice
from book_card import cover_pixmap


class BookDialog(QDialog):
    def __init__(self, parent, book=None):
        super().__init__(parent)
        self.parent_app = parent
        self.book = book or {}
        self.setWindowTitle(text('edit_book' if book else 'add_new_book'))
        self.resize(680, 630)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(12)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        root.addWidget(label(
            tx('Kitap bilgilerini ve koleksiyon durumunu düzenle.', 'Edit book information and collection status.'),
            'muted',
            True
        ))
        scroll = QScrollArea()
        content = QWidget()
        themed_scroll(scroll, content)
        root.addWidget(scroll, 1)
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.fields = {}
        def field(key, name, row, col, options=None):
            v = self.book.get(key, '')
            cell = QVBoxLayout()
            cell.setSpacing(5)
            cell.addWidget(label(name, 'eyebrow'))
            if options is not None:
                inp = combo([(x, x) for x in options], True)
                inp.setCurrentText(str(v or ''))
                inp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            else:
                inp = QLineEdit(str(v or ''))
                inp.setClearButtonEnabled(True)
            inp.setAccessibleName(name)
            cell.addWidget(inp)
            grid.addLayout(cell, row, col)
            self.fields[key] = inp
            return inp
        info = QFrame()
        info.setObjectName('formSection')
        info_l = QVBoxLayout(info)
        info_l.setContentsMargins(14, 12, 14, 14)
        info_l.setSpacing(9)
        info_l.addWidget(label(tx('Kitap bilgileri', 'Book information'), 'section'))
        field('title', tx('Kitap adı *', 'Book title *'), 0, 0)
        field('author', tx('Yazar *', 'Author *'), 0, 1)
        field('isbn', 'ISBN', 1, 0)
        field('publisher', tx('Yayınevi', 'Publisher'), 1, 1)
        field('year', tx('Basım yılı', 'Publication year'), 2, 0)
        field('language', tx('Dil', 'Language'), 2, 1, parent.values('language'))
        cat = field('category', tx('Kategori', 'Category'), 3, 0, parent.values('category'))
        sub = field(
            'subcategory',
            tx('Alt kategori', 'Subcategory'),
            3,
            1,
            parent.values('subcategory', self.book.get('category'))
        )
        def category_changed(value):
            old = sub.currentText()
            sub.blockSignals(True)
            sub.clear()
            sub.addItems(parent.values('subcategory', value))
            sub.setCurrentText(old)
            sub.blockSignals(False)
        cat.currentTextChanged.connect(category_changed)
        info_l.addLayout(grid)
        body.addWidget(info)
        status_panel = QFrame()
        status_panel.setObjectName('formSection')
        status_l = QVBoxLayout(status_panel)
        status_l.setContentsMargins(14, 12, 14, 14)
        status_l.setSpacing(8)
        status_l.addWidget(label(tx('Koleksiyon', 'Collection'), 'section'))
        statuses = [(text(k), k) for k in ('unread', 'in_progress', 'read')]
        self.status = combo(statuses)
        set_combo(self.status, self.book.get('reading_status', 'unread'))
        self.stock = combo([(text('available'), True), (text('borrowed'), False)])
        set_combo(self.stock, self.book.get('owned', True))
        form = QFormLayout()
        form.addRow(text('reading_status').capitalize(), self.status)
        form.addRow(text('stock_status').capitalize(), self.stock)
        status_l.addLayout(form)
        body.addWidget(status_panel)
        cover_panel = QFrame()
        cover_panel.setObjectName('formSection')
        cover_l = QVBoxLayout(cover_panel)
        cover_l.setContentsMargins(14, 12, 14, 14)
        cover_l.setSpacing(8)
        cover_l.addWidget(label(tx('Kapak görseli', 'Cover image'), 'section'))
        cover_row = QHBoxLayout()
        self.preview = QLabel()
        self.preview.setFixedSize(74, 104)
        cover_row.addWidget(self.preview)
        right = QVBoxLayout()
        self.cover = QLineEdit('' if self.book.get('cover') == 'default' else self.book.get('cover', ''))
        self.cover.setPlaceholderText(tx('Yerel dosya veya https:// adresi', 'Local file or https:// address'))
        right.addWidget(self.cover)
        picks = QHBoxLayout()
        picks.addWidget(button(text('browse'), self.browse))
        picks.addWidget(button(tx('Kaldır', 'Remove'), self.cover.clear))
        right.addLayout(picks)
        right.addWidget(label(
            tx('URL yalnızca kaydederken indirilir.', 'URLs are downloaded only when saving.'),
            'muted',
            True
        ))
        cover_row.addLayout(right, 1)
        cover_l.addLayout(cover_row)
        body.addWidget(cover_panel)
        body.addStretch()
        self.cover.textChanged.connect(self.update_preview)
        self.fields['title'].textChanged.connect(self.update_preview)
        self.fields['author'].textChanged.connect(self.update_preview)
        self.update_preview()
        root.addWidget(divider())
        root.addLayout(dialog_footer(text('cancel'), self.reject, text('save'), self.save))
        self.fields['title'].setFocus()

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            text('select_cover'),
            '',
            'Images (*.png *.jpg *.jpeg *.webp *.bmp)'
        )
        if path:
            self.cover.setText(path)

    def update_preview(self):
        self.preview.setPixmap(cover_pixmap(
            {'cover': self.cover.text().strip(), 'title': self.fields['title'].text(), 'author': self.fields['author'].text()},
            QSize(74, 104),
            self.parent_app.theme
        ))

    def save(self):
        d = {k: (w.currentText() if isinstance(w, QComboBox) else w.text()).strip() for k, w in self.fields.items()}
        if not d['title'] or not d['author']:
            localized_notice(
                self,
                text('warning'),
                tx('Kitap adı ve yazar zorunludur.', 'Book title and author are required.')
            )
            return
        if d['year'] and (not d['year'].isdigit() or not 1 <= int(d['year']) <= 9999):
            localized_notice(
                self,
                text('warning'),
                tx('Geçerli bir basım yılı girin.', 'Enter a valid publication year.')
            )
            return
        d['year'] = int(d['year']) if d['year'] else None
        d.update(
            owned=self.stock.currentData(),
            reading_status=self.status.currentData(),
            cover=self.cover.text().strip() or 'default'
        )
        if d['cover'] != 'default' and not d['cover'].startswith(('https://', 'http://')) and not Path(d['cover']).is_file():
            localized_notice(self, text('warning'), tx('Kapak dosyası bulunamadı.', 'Cover file not found.'))
            return
        if self.parent_app.save_book(d, self.book.get('id')):
            self.accept()

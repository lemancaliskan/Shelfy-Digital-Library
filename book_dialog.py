"""Book creation and editing dialog."""
from pathlib import Path
import tempfile
import uuid
from data_manager import download_cover_file
from cover_security import is_remote_source, local_cover_path, parse_https, MAX_PIXELS, MAX_DIMENSION
from PySide6.QtCore import QSize, QTemporaryDir, Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout,
    QApplication, QLabel, QLineEdit, QComboBox, QFileDialog, QScrollArea, QWidget, QFrame, QSizePolicy, QSpinBox, QInputDialog)
from modern_ui import tx, text, label, button, combo, set_combo, themed_scroll, divider, dialog_footer, localized_notice, resize_dialog
from book_card import cover_pixmap
from library_features import valid_isbn, duplicates, tags_of, rating_of, isbn_key, canonical
from library_health import next_series_number, metadata_values
from reading_features import FORMATS, MAX_PAGES, reading_of, current_session, resets_progress
from reading_ui import format_caption
from rating_stars import StarRating
from date_input import DateInput
from collection_features import LOAN_STATES, loan_of
from collection_features import ownership_of
from collection_management_ui import ownership_options
from modern_ui import confirm_delete


def _set_metadata_text(widget, value):
    """An empty metadata field is not the first item in its suggestion list."""
    value = str(value or '')
    widget.setCurrentIndex(widget.findText(value, Qt.MatchExactly | Qt.MatchCaseSensitive) if value else -1)
    widget.setEditText(value)
    widget.lineEdit().setCursorPosition(0)


def _metadata_combo(options, value):
    """Keep long library records from defining the minimum width of the form."""
    widget = combo([(x, x) for x in options], True)
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    widget.setMinimumContentsLength(12)
    widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    if widget.completer():
        widget.completer().setCaseSensitivity(Qt.CaseInsensitive)
        widget.completer().setFilterMode(Qt.MatchContains)
    _set_metadata_text(widget, value)
    return widget


def _flexible_form(layout):
    # Long translated labels may use their own row rather than squeeze the input.
    layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return layout


class BookDialog(QDialog):
    def __init__(self, parent, book=None, *, initial_series='', template=None):
        super().__init__(parent)
        self.parent_app = parent
        # A template is a new draft, never a second copy of personal reading history.
        self.book = book or ({k: template[k] for k in ('author', 'publisher', 'language', 'category', 'subcategory', 'series', 'tags') if k in template} if template else {})
        self.is_template = template is not None and book is None
        catalog = parent.db.get_all_books()
        if self.is_template and template.get('reading'):
            self.book['reading'] = {'format': reading_of(template)['format']}

        self.add_another = False
        self.cover_temp = None
        self.downloading = False
        self.setAcceptDrops(True)
        self.setWindowTitle(text('edit_book' if book else 'add_new_book'))
        resize_dialog(self, 680, 630)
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
        # Normally the form fits horizontally; allow access rather than clip
        # content on very narrow screens or unusually large system fonts.
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.form_scroll = scroll
        root.addWidget(scroll, 1)
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.fields = {}
        def field(key, name, row, col, options=None):
            v = self.book.get(key, '')
            cell = QVBoxLayout()
            cell.setSpacing(5)
            caption = label(name, 'eyebrow', True)
            cell.addWidget(caption)
            if options is not None:
                inp = _metadata_combo(options, v)
            else:
                inp = QLineEdit(str(v or ''))
                inp.setClearButtonEnabled(True)
                inp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            inp.setAccessibleName(name)
            caption.setBuddy(inp)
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
        field('author', tx('Yazar *', 'Author *'), 0, 1, parent.values('author'))
        isbn = field('isbn', 'ISBN', 1, 0)
        isbn.editingFinished.connect(lambda: isbn.setText(isbn_key(isbn.text())))
        field('publisher', tx('Yayınevi', 'Publisher'), 1, 1, parent.values('publisher'))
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
            _set_metadata_text(sub, old)
            sub.blockSignals(False)
        cat.currentTextChanged.connect(category_changed)
        info_l.addLayout(grid)
        body.addWidget(info)
        # Keep the supplementary book fields inline, above ownership and loans.
        self.optional_panel = QWidget(info)
        extra = _flexible_form(QFormLayout(self.optional_panel))
        extra.setContentsMargins(0, 0, 0, 0)
        self.series = _metadata_combo([''] + parent.values('series'),
                                      self.book.get('series') or (initial_series if book is None else ''))
        self.series_number = QSpinBox()
        self.series_number.setRange(0, 10000)
        self.series_number.setSpecialValueText(tx('Belirtilmedi', 'Not specified'))
        self.series_number.setValue(int(self.book.get('series_number') or 0))
        self.tags = QLineEdit(', '.join(tags_of(self.book)))
        self.tags.setPlaceholderText(tx('Virgülle ayır', 'Separate with commas'))
        tag_row = QWidget(self.optional_panel)
        tag_layout = QHBoxLayout(tag_row)
        tag_layout.setContentsMargins(0, 0, 0, 0)
        tag_layout.addWidget(self.tags, 1)
        known_tags = [v for v, _ in metadata_values(catalog, 'tag')]
        def pick_tag():
            if not known_tags:
                return
            tag, ok = QInputDialog.getItem(self, tx('Etiket seç', 'Choose tag'), tx('Mevcut etiketler', 'Existing tags'), known_tags, 0, False)
            if ok and canonical(tag) not in {canonical(t) for t in self.tags.text().split(',')}:
                self.tags.setText(', '.join([t.strip() for t in self.tags.text().split(',') if t.strip()] + [tag]))
        tag_pick = button(tx('Seç', 'Choose'), pick_tag)
        tag_pick.setEnabled(bool(known_tags))
        tag_pick.setAutoDefault(False)
        tag_layout.addWidget(tag_pick)
        # Suggest a number only on a new draft, never overwrite a manual number.
        self.suggested_number = 0
        def suggest_number(*_):
            if book is None and self.series_number.value() in (0, self.suggested_number):
                self.suggested_number = next_series_number(catalog, self.series.currentText())
                self.series_number.setValue(self.suggested_number)
        self.series.currentTextChanged.connect(suggest_number)
        suggest_number()

        self.format = combo([(format_caption(x), x) for x in FORMATS])
        reading = reading_of(self.book)
        set_combo(self.format, reading['format'])
        self.pages = QSpinBox()
        self.pages.setRange(0, MAX_PAGES)
        self.pages.setSpecialValueText(tx('Bilinmiyor', 'Unknown'))
        self.pages.setValue(reading['total_pages'])
        self.rating = StarRating(rating_of(self.book), parent.theme, self.optional_panel)
        for title, widget in [(tx('Seri', 'Series'), self.series), (tx('Seri sırası', 'Series number'), self.series_number),
                              (tx('Etiketler', 'Tags'), tag_row), (tx('Format', 'Format'), self.format),
                              (tx('Toplam sayfa', 'Total pages'), self.pages), (tx('Puanım', 'My rating'), self.rating)]:
            extra.addRow(title, widget)
            target = self.tags if widget is tag_row else widget
            target.setAccessibleName(title)
            caption = extra.labelForField(widget)
            if isinstance(caption, QLabel):
                caption.setBuddy(target)
        info_l.addWidget(self.optional_panel)
        status_panel = QFrame()
        status_panel.setObjectName('formSection')
        status_l = QVBoxLayout(status_panel)
        status_l.setContentsMargins(14, 12, 14, 14)
        status_l.setSpacing(8)
        status_l.addWidget(label(tx('Koleksiyon', 'Collection'), 'section'))
        statuses = [(text(k), k) for k in ('unread', 'in_progress', 'read')]
        self.status = combo(statuses)
        set_combo(self.status, self.book.get('reading_status', 'unread'))
        self.stock = combo(ownership_options())
        scope, direction = parent.scope
        default_stock = 'wishlist' if scope == 'wishlist' else 'owned'
        if scope == 'loans' and direction in ('borrowed_in', 'loaned_out'):
            default_stock = direction
        initial_stock = ownership_of(self.book) if book else default_stock
        set_combo(self.stock, initial_stock)
        form = _flexible_form(QFormLayout())
        form.addRow(text('reading_status').capitalize(), self.status)
        form.addRow(text('stock_status').capitalize(), self.stock)
        self.status.setAccessibleName(text('reading_status').capitalize())
        self.stock.setAccessibleName(text('stock_status').capitalize())
        status_l.addLayout(form)
        self.loan_person = QLineEdit(loan_of(self.book)['person'])
        self.loan_date = DateInput(loan_of(self.book)['date'], parent.theme)
        self.loan_due = DateInput(loan_of(self.book)['due_date'], parent.theme, allow_future=True)
        self.loan_panel = QWidget(status_panel)
        loan_form = _flexible_form(QFormLayout(self.loan_panel))
        loan_form.setContentsMargins(0, 0, 0, 0)
        loan_form.addRow(tx('Kişi', 'Person'), self.loan_person)
        loan_form.addRow(tx('Ödünç tarihi', 'Loan date'), self.loan_date)
        loan_form.addRow(tx('İade tarihi', 'Due date'), self.loan_due)
        for control in (self.loan_person, self.loan_date, self.loan_due):
            caption = loan_form.labelForField(control)
            if isinstance(caption, QLabel):
                control.setAccessibleName(caption.text())
        status_l.addWidget(self.loan_panel)
        self.stock.currentIndexChanged.connect(lambda: self.loan_panel.setVisible(self.stock.currentData() in LOAN_STATES))
        self.loan_panel.setVisible(initial_stock in LOAN_STATES)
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
        self.cover.setAcceptDrops(False)
        self.cover.setPlaceholderText(tx('Yerel dosya veya https:// adresi', 'Local file or https:// address'))
        right.addWidget(self.cover)
        picks = QHBoxLayout()
        picks.addWidget(button(text('browse'), self.browse))
        picks.addWidget(button(tx('Yapıştır', 'Paste'), self.paste_cover))
        picks.addWidget(button(tx('Kaldır', 'Remove'), self.cover.clear))
        right.addLayout(picks)
        right.addWidget(label(
            tx('Görseli sürükleyebilir veya panodan yapıştırabilirsin. URL kaydederken indirilir.', 'Drop an image or paste from the clipboard. URLs download on save.'),
            'muted',
            True
        ))
        cover_row.addLayout(right, 1)
        cover_l.addLayout(cover_row)
        body.addWidget(cover_panel)
        body.addStretch()
        self.cover.textChanged.connect(self.update_preview)
        self.fields['title'].textChanged.connect(self.update_preview)
        self.fields['author'].currentTextChanged.connect(self.update_preview)
        self.update_preview()
        root.addWidget(divider())
        footer = dialog_footer(text('cancel'), self.reject, text('save'), self.save)
        if not book and not self.is_template:
            footer.insertWidget(0, button(tx('Kaydet ve yeni ekle', 'Save and add another'), self.save_another))
        root.addLayout(footer)
        self.fields['title'].setFocus()
        self.initial = self.draft()

    def draft(self):
        return (tuple(w.currentText() if isinstance(w, QComboBox) else w.text() for w in self.fields.values()),
                self.status.currentData(), self.stock.currentData(), self.cover.text(), self.series.currentText(),
                self.series_number.value(), self.tags.text(), self.format.currentData(), self.pages.value(), self.rating.value(),
                self.loan_person.text(), self.loan_date.date_text(), self.loan_due.date_text())

    def reject(self):
        if self.downloading:
            return
        if self.draft() == self.initial or confirm_delete(self, tx('Kaydedilmemiş değişiklikler', 'Unsaved changes'),
                tx('Değişiklikleri kaydetmeden çıkılsın mı?', 'Leave without saving changes?'), tx('Vazgeç', 'Discard changes')):
            super().reject()

    def done(self, result):
        super().done(result)
        if self.cover_temp is not None:
            self.cover_temp.remove()
            self.cover_temp = None

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            text('select_cover'),
            '',
            'Images (*.png *.jpg *.jpeg *.webp *.bmp)'
        )
        if path:
            self.cover.setText(path)

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasUrls() and any(url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp', '.bmp') for url in mime.urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if url.isLocalFile() and path.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp', '.bmp'):
                try:
                    local_cover_path(path)
                except (OSError, ValueError):
                    continue
                self.cover.setText(str(path))
                event.acceptProposedAction()
                return

    def paste_cover(self):
        image = QApplication.clipboard().image()
        if image.isNull():
            localized_notice(self, text('warning'), tx('Panoda görsel yok.', 'No image in clipboard.'))
            return
        if (image.width() * image.height() > MAX_PIXELS or max(image.width(), image.height()) > MAX_DIMENSION):
            localized_notice(self, text('error'), tx('Görsel kaydedilemedi.', 'Unable to save image.'))
            return
        if self.cover_temp is None:
            self.cover_temp = QTemporaryDir()
        path = Path(self.cover_temp.path()) / 'clipboard.png'
        if not self.cover_temp.isValid() or not image.save(str(path)):
            localized_notice(self, text('error'), tx('Görsel kaydedilemedi.', 'Unable to save image.'))
            return
        self.cover.setText(str(path))
        self.update_preview()

    def save_another(self):
        self.add_another = True
        self.save()
        if not self.result() and not self.downloading:
            self.add_another = False

    def update_preview(self):
        self.preview.setPixmap(cover_pixmap(
            {'cover': self.cover.text().strip(), 'title': self.fields['title'].text(), 'author': self.fields['author'].currentText()},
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
        d['isbn'] = isbn_key(d['isbn'])
        d.update(
            ownership=self.stock.currentData(),
            owned=self.stock.currentData() == 'owned',
            reading_status=self.status.currentData(),
            cover=self.cover.text().strip() or 'default'
        )
        d.update(series=self.series.currentText().strip(), series_number=self.series_number.value(),
                 tags=self.tags.text().split(','), rating=self.rating.value())
        if d['ownership'] in LOAN_STATES:
            d['loan'] = {'person': self.loan_person.text().strip(), 'date': self.loan_date.date_text(), 'due_date': self.loan_due.date_text()}
        if self.book.get('id') and resets_progress(self.book, d['reading_status']) and not confirm_delete(self,
                tx('İlerlemeyi sıfırla', 'Reset progress'),
                tx('Mevcut ilerleme sıfırlanacak. Önceki okuma kayıtları korunacak.', 'Current progress will reset. Previous reading records will be preserved.'),
                tx('Sıfırla', 'Reset')):
            return
        reading = reading_of(self.book)
        if self.is_template or reading['format'] != self.format.currentData() or reading['total_pages'] != self.pages.value():
            d['reading_update'] = {'format': self.format.currentData(), 'total_pages': self.pages.value()}
        if d['cover'] != 'default':
            try:
                if is_remote_source(d['cover']):
                    parse_https(d['cover'])
                else:
                    local_cover_path(d['cover'])
            except (OSError, ValueError) as exc:
                localized_notice(self, text('warning'), str(exc))
                return
        if not valid_isbn(d['isbn']) and not confirm_delete(self, text('warning'), tx('ISBN geçerli görünmüyor. Yine de kaydedilsin mi?', 'ISBN appears invalid. Save anyway?'), tx('Yine de kaydet', 'Save anyway')):
            return
        matches = duplicates(self.parent_app.db.get_all_books(), d, self.book.get('id'))
        if matches and not confirm_delete(self, tx('Benzer kitap', 'Possible duplicate'), tx('Aynı ISBN veya kitap adı ve yazar mevcut. Yine de kaydedilsin mi?', 'A matching ISBN or title and author exists. Save anyway?'), tx('Yine de kaydet', 'Save anyway')):
            return
        if is_remote_source(d['cover']):
            if self.parent_app.jobs.busy:
                self.add_another = False
                localized_notice(self, text('warning'), tx('Yerel işlem devam ediyor. Tekrar dene.', 'A local operation is running. Try again.'))
                return
            temp = tempfile.TemporaryDirectory(prefix='shelfy-cover-')
            url = d['cover']
            self.downloading = True
            self.setEnabled(False)
            self.parent_app.statusBar().showMessage(tx('Kapak indiriliyor…', 'Downloading cover…'))
            def finished(path, error):
                self.downloading = False
                self.setEnabled(True)
                try:
                    if error:
                        self.add_another = False
                        localized_notice(self, text('error'), str(error))
                    else:
                        d['cover'] = path
                        if self.parent_app.save_book(d, self.book.get('id')):
                            self.accept()
                        else:
                            self.add_another = False
                finally:
                    temp.cleanup()
                    self.parent_app.statusBar().clearMessage()
            self.parent_app.jobs.start(lambda: download_cover_file(url, temp.name, uuid.uuid4().hex), finished)
            return
        if self.parent_app.save_book(d, self.book.get('id')):
            self.accept()

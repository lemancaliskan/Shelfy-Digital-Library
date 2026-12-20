"""User-defined, automatically evaluated library collections."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QCheckBox, QWidget, QScrollArea, QComboBox, QSizePolicy
from modern_ui import txf, tx, text, label, combo, set_combo, divider, dialog_footer, localized_notice, themed_scroll, resize_dialog
from library_features import smart_matches, tags_of
from reading_features import FORMATS
from reading_ui import format_caption
from collection_management_ui import ownership_options, filter_options


class SmartCollectionDialog(QDialog):
    def __init__(self, parent, entry=None):
        super().__init__(parent)
        self.entry = entry or {}
        self.rules = self.entry.get('rules', {})
        self.result_data = None
        self.setWindowTitle(tx('Akıllı koleksiyon', 'Smart collection'))
        resize_dialog(self, 520, 620)
        self.books = parent.db.get_all_books()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.addWidget(label(self.windowTitle(), 'dialogTitle'))
        layout.addWidget(label(tx('Tüm seçili koşulları karşılayan kitaplar otomatik eklenir.', 'Books matching every selected rule appear automatically.'), 'muted', True))
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.name = QLineEdit(self.entry.get('name', ''))
        form.addRow(tx('Koleksiyon adı', 'Collection name'), self.name)
        self.fields = {}
        for field, caption in [('category', text('category')), ('subcategory', tx('Alt kategori', 'Subcategory')), ('author', tx('Yazar', 'Author')), ('language', tx('Dil', 'Language')), ('series', tx('Seri', 'Series')), ('tag', tx('Etiket', 'Tag'))]:
            values = sorted({t for b in self.books for t in tags_of(b)}) if field == 'tag' else parent.values(field)
            w = combo([('', '')] + [(x, x) for x in values], True)
            w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            w.setMinimumContentsLength(12)
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            w.setCurrentText(self.rules.get(field, ''))
            form.addRow(caption, w)
            self.fields[field] = w
        self.status = combo([(text('all'), '')] + [(text(k), k) for k in ('unread', 'in_progress', 'read')])
        set_combo(self.status, self.rules.get('reading_status', ''))
        form.addRow(tx('Okuma durumu', 'Reading status'), self.status)
        self.rating = combo([(text('all'), 0)] + [(f'{i} / 5', i) for i in range(1, 6)])
        set_combo(self.rating, self.rules.get('min_rating', 0))
        form.addRow(tx('En az puan', 'Minimum rating'), self.rating)
        self.exact = {}
        for key, caption, choices in [('format', tx('Format', 'Format'), [(format_caption(x), x) for x in FORMATS]),
                                      ('ownership', tx('Sahiplik', 'Ownership'), ownership_options()),
                                      ('pages', tx('Sayfa sayısı', 'Pages'), filter_options('pages')),
                                      ('rating', tx('Tam puan', 'Exact rating'), [(str(i), i) for i in range(6)]),
                                      ('loan_due', tx('İade durumu', 'Loan due'), filter_options('loan_due'))]:
            widget = combo([(text('all'), None)] + choices)
            set_combo(widget, self.rules.get(key))
            form.addRow(caption, widget)
            self.exact[key] = widget
        self.favorite = QCheckBox(tx('Yalnızca favoriler', 'Favorites only'))
        self.favorite.setChecked(self.rules.get('favorite', False))
        form.addRow(self.favorite)
        panel = QWidget()
        panel.setLayout(form)
        scroll = QScrollArea()
        themed_scroll(scroll, panel)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        layout.addWidget(scroll, 1)
        self.match_count = label('', 'muted')
        layout.addWidget(self.match_count)
        for widget in self.fields.values():
            widget.currentTextChanged.connect(self.update_matches)
        for widget in (self.status, self.rating, *self.exact.values()):
            widget.currentIndexChanged.connect(self.update_matches)
        self.favorite.toggled.connect(self.update_matches)
        self.update_matches()
        layout.addWidget(divider())
        layout.addLayout(dialog_footer(text('cancel'), self.reject, text('save'), self.save))

    def current_rules(self):
        rules = {k: w.currentText().strip() for k, w in self.fields.items() if w.currentText().strip()}
        if self.status.currentData():
            rules['reading_status'] = self.status.currentData()
        if self.rating.currentData():
            rules['min_rating'] = self.rating.currentData()
        if self.favorite.isChecked():
            rules['favorite'] = True
        for key, widget in self.exact.items():
            if widget.currentData() is not None:
                rules[key] = widget.currentData()
        return rules

    def update_matches(self, *_):
        count = sum(smart_matches(b, self.current_rules()) for b in self.books)
        self.match_count.setText(txf('{0} eşleşen kitap', '{0} matching books', count))

    def save(self):
        name = self.name.text().strip()
        rules = self.current_rules()
        if not name or not rules:
            localized_notice(self, text('warning'), tx('Bir ad ve en az bir koşul gir.', 'Enter a name and at least one rule.'))
            return
        self.result_data = (name, rules)
        self.accept()

"""User-defined, automatically evaluated library collections."""
from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QCheckBox
from modern_ui import tx, text, label, combo, set_combo, divider, dialog_footer, localized_notice


class SmartCollectionDialog(QDialog):
    def __init__(self, parent, entry=None):
        super().__init__(parent)
        self.entry = entry or {}
        self.rules = self.entry.get('rules', {})
        self.result_data = None
        self.setWindowTitle(tx('Akıllı koleksiyon', 'Smart collection'))
        self.resize(480, 440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.addWidget(label(self.windowTitle(), 'dialogTitle'))
        layout.addWidget(label(tx('Tüm seçili koşulları karşılayan kitaplar otomatik eklenir.', 'Books matching every selected rule appear automatically.'), 'muted', True))
        form = QFormLayout()
        self.name = QLineEdit(self.entry.get('name', ''))
        form.addRow(tx('Koleksiyon adı', 'Collection name'), self.name)
        self.fields = {}
        for field, caption in [('category', text('category')), ('subcategory', tx('Alt kategori', 'Subcategory')), ('author', tx('Yazar', 'Author')), ('language', tx('Dil', 'Language'))]:
            w = combo([('', '')] + [(x, x) for x in parent.values(field)], True)
            w.setCurrentText(self.rules.get(field, ''))
            form.addRow(caption, w)
            self.fields[field] = w
        self.status = combo([(text('all'), '')] + [(text(k), k) for k in ('unread', 'in_progress', 'read')])
        set_combo(self.status, self.rules.get('reading_status', ''))
        form.addRow(tx('Okuma durumu', 'Reading status'), self.status)
        self.rating = combo([(text('all'), 0)] + [(f'{i} / 5', i) for i in range(1, 6)])
        set_combo(self.rating, self.rules.get('min_rating', 0))
        form.addRow(tx('En az puan', 'Minimum rating'), self.rating)
        self.favorite = QCheckBox(tx('Yalnızca favoriler', 'Favorites only'))
        self.favorite.setChecked(self.rules.get('favorite', False))
        form.addRow(self.favorite)
        layout.addLayout(form)
        layout.addStretch()
        layout.addWidget(divider())
        layout.addLayout(dialog_footer(text('cancel'), self.reject, text('save'), self.save))

    def save(self):
        name = self.name.text().strip()
        rules = {k: w.currentText().strip() for k, w in self.fields.items() if w.currentText().strip()}
        if self.status.currentData():
            rules['reading_status'] = self.status.currentData()
        if self.rating.currentData():
            rules['min_rating'] = self.rating.currentData()
        if self.favorite.isChecked():
            rules['favorite'] = True
        if not name or not rules:
            localized_notice(self, text('warning'), tx('Bir ad ve en az bir koşul gir.', 'Enter a name and at least one rule.'))
            return
        self.result_data = (name, rules)
        self.accept()

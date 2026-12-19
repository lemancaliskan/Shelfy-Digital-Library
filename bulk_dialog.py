"""Compact bulk actions dialog; one atomic write per operation."""
from PySide6.QtWidgets import QDialog, QVBoxLayout, QFormLayout
from modern_ui import txf, tx, text, label, combo, dialog_footer


class BulkDialog(QDialog):
    def __init__(self, parent, count):
        super().__init__(parent)
        self.setWindowTitle(tx('Toplu düzenle', 'Bulk edit'))
        self.resize(450, 240)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.addWidget(label(txf('{0} kitap seçildi', '{0} books selected', count), 'dialogTitle'))
        form = QFormLayout()
        unchanged = tx('Değiştirme', 'Leave unchanged')
        self.status = combo([(unchanged, '')] + [(text(k), k) for k in ('unread', 'in_progress', 'read')])
        self.favorite = combo([(unchanged, ''), (tx('Favoriye ekle', 'Add to favorites'), 'yes'), (tx('Favoriden çıkar', 'Remove from favorites'), 'no')])
        self.collection = combo([(unchanged, '')] + [(x, x) for x in parent.db.get_custom_lists()])
        form.addRow(tx('Okuma durumu', 'Reading status'), self.status)
        form.addRow(tx('Favoriler', 'Favorites'), self.favorite)
        form.addRow(tx('Koleksiyona ekle', 'Add to collection'), self.collection)
        layout.addLayout(form)
        layout.addStretch()
        layout.addLayout(dialog_footer(text('cancel'), self.reject, text('save'), self.accept))

    def changes(self):
        favorite = self.favorite.currentData()
        return {'status': self.status.currentData() or None, 'favorite': None if not favorite else favorite == 'yes', 'collection': self.collection.currentData() or None}

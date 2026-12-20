"""In-window application preferences and local data management."""
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QVBoxLayout, QHBoxLayout, QFormLayout,
                               QCheckBox, QFileDialog, QTabWidget, QWidget, QScrollArea)
from modern_ui import txf, tx, text, label, button, combo, set_combo, divider, themed_scroll, confirm_delete, localized_notice
from collection_management_ui import SORT_KEYS, import_csv, export_csv
from backup_manager import make_backup, restore_backup
from refinement_tools import backup_snapshot, unused_covers, quarantine_covers
from library_features import APP_VERSION
from translations import get_language, language_options


def setting_bool(settings, key, default=True):
    return str(settings.value(key, default)).lower() in ('true', '1', 'yes')


class SettingsPage(QWidget):
    """Persistent preferences page; drafts are applied explicitly or reset."""
    def __init__(self, parent):
        super().__init__(parent)
        self.app = parent
        self.setObjectName('canvas')
        self._localized = []
        self._combos = []
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 14)
        root.setSpacing(12)
        root.addWidget(self.localized_label('Ayarlar', 'Settings', 'heading'))
        self.tabs = QTabWidget()
        self.tabs.setObjectName('detailTabs')
        root.addWidget(self.tabs, 1)

        layout = self.add_tab('Görünüm', 'Appearance')
        layout.addWidget(self.localized_label('Kişiselleştirme', 'Personalization', 'section'))
        form = QFormLayout()
        form.setSpacing(12)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.theme = self.localized_combo([('Sistem', 'System', 'System'), ('Açık', 'Light', 'Light'), ('Koyu', 'Dark', 'Dark')])
        self.language = combo(language_options())
        self.size = self.localized_combo([('Küçük', 'Small', 'small'), ('Orta', 'Medium', 'medium'), ('Büyük', 'Large', 'large')])
        self.mode = self.localized_combo([('Minimal', 'Minimal', 'minimal'), ('Standart', 'Standard', 'standard'), ('Detaylı', 'Detailed', 'detailed')])
        self.sort = combo([(text(k), k) for k in SORT_KEYS])
        self.start_page = self.localized_combo([('Kütüphanem','My library','library'),('Okuma alanım','My reading space','home')])
        for tr, en, widget in [('Tema', 'Theme', self.theme), ('Dil', 'Language', self.language),
                               ('Kart boyutu', 'Card size', self.size), ('Kart görünümü', 'Card appearance', self.mode),
                               ('Varsayılan sıralama', 'Default sorting', self.sort), ('Başlangıç ekranı','Startup page',self.start_page)]:
            field = self.localized_label(tr, en)
            field.setBuddy(widget)
            widget.setAccessibleName(tx(tr, en))
            self._localized.append((widget, tr, en, 'accessible'))
            form.addRow(field, widget)
        layout.addLayout(form)
        layout.addWidget(self.localized_label('Kart önizlemesi', 'Card preview', 'section'))
        self.preview_host = QWidget()
        self.preview_layout = QHBoxLayout(self.preview_host)
        self.preview_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.preview_host)
        self.preview_card = None
        for control in (self.size, self.mode, self.theme):
            control.currentIndexChanged.connect(self.update_card_preview)
        layout.addWidget(divider())
        layout.addWidget(self.localized_label('Kütüphane deneyimi', 'Library experience', 'section'))
        self.animations = self.localized_check('Kart animasyonlarını kullan', 'Enable card animations')
        self.remember = self.localized_check('Son kütüphane görünümünü hatırla', 'Remember last library view')
        layout.addWidget(self.animations)
        layout.addWidget(self.remember)
        self.recent = self.localized_check('Son görüntülenen kitapları hatırla', 'Remember recently viewed books')
        layout.addWidget(self.recent)
        layout.addStretch(1)

        layout = self.add_tab('Veri ve gizlilik', 'Data & privacy')
        layout.addWidget(self.localized_label('Yedekleme ve kurtarma', 'Backup & recovery', 'section'))
        layout.addWidget(self.localized_label('Kütüphane verilerin cihazında saklanır.', 'Your library is stored on this device.', 'muted', True))
        self.auto = self.localized_check('Günlük otomatik yedekleme (son 7 yedek)', 'Daily automatic backups (last 7 backups)')
        layout.addWidget(self.auto)
        layout.addWidget(self.localized_label('Yedekler kitapları, kapakları, notları, alıntıları, koleksiyonları ve okuma geçmişini içerir.', 'Backups include books, covers, notes, quotes, collections and reading history.', 'muted', True))
        for tr, en, callback in [('ZIP yedeği oluştur', 'Create ZIP backup', self.backup),
                                  ('ZIP yedeğinden geri yükle', 'Restore ZIP backup', self.restore),
                                  ('Veri klasörünü aç', 'Open data folder', self.open_folder)]:
            layout.addWidget(self.localized_button(tr, en, callback))
        layout.addWidget(divider())
        layout.addWidget(self.localized_button('Kütüphane kontrolü', 'Library review', self.library_review))
        layout.addWidget(self.localized_button('Silinen kitaplar', 'Deleted books', self.deleted_books))
        layout.addWidget(self.localized_button('Kullanılmayan kapakları ayır', 'Quarantine unused covers', self.cleanup_covers))
        layout.addWidget(self.localized_label('CSV aktarımı', 'CSV transfer', 'section'))
        row = QHBoxLayout()
        row.addWidget(self.localized_button('CSV içe aktar', 'Import CSV', lambda: import_csv(parent)))
        row.addWidget(self.localized_button('CSV dışa aktar', 'Export CSV', lambda: export_csv(parent)))
        layout.addLayout(row)
        layout.addStretch(1)

        layout = self.add_tab('Hakkında', 'About')
        layout.addWidget(label('Shelfy Digital Library', 'dialogTitle'))
        self.version_label = label(txf('Sürüm {0} · MIT', 'Version {0} · MIT', APP_VERSION), 'muted')
        layout.addWidget(self.version_label)
        layout.addWidget(self.localized_label('Ücretsiz, açık kaynaklı kişisel kütüphane.', 'A free, open-source personal library.', 'muted', True))
        layout.addWidget(button('GitHub', lambda: QDesktopServices.openUrl(QUrl('https://github.com/lemancaliskan/Shelfy-Digital-Library'))), 0, Qt.AlignLeft)
        layout.addWidget(divider())
        layout.addWidget(self.localized_label('Klavye kısayolları', 'Keyboard shortcuts', 'section'))
        shortcuts = QFormLayout()
        shortcuts.setSpacing(8)
        for key, tr, en in [('Ctrl+N', 'Kitap ekle', 'Add book'), ('Ctrl+F', 'Ara', 'Search'),
                            ('Ctrl+K','Hızlı arama','Quick search'), ('Ctrl+L', 'Koleksiyon oluştur', 'Create collection'), ('Alt+Down', 'Takvim aç', 'Open calendar'), ('Esc', 'Arama ve filtreleri temizle veya seçimden çık', 'Clear search and filters or exit selection')]:
            shortcuts.addRow(label(key, 'muted'), self.localized_label(tr, en))
        layout.addLayout(shortcuts)
        layout.addStretch(1)

        root.addWidget(divider())
        footer = QHBoxLayout()
        footer.addStretch(1)
        self.reset_button = self.localized_button('Vazgeç', 'Discard changes', self.load_values)
        self.apply_button = self.localized_button('Uygula', 'Apply', self.apply, 'primary')
        self.apply_button.setMinimumWidth(100)
        footer.addWidget(self.reset_button)
        footer.addWidget(self.apply_button)
        root.addLayout(footer)
        self.load_values()

    def add_tab(self, tr, en):
        scroll = QScrollArea()
        content = QWidget()
        themed_scroll(scroll, content)
        outer = QHBoxLayout(content)
        outer.setContentsMargins(0, 0, 0, 0)
        panel = QWidget()
        panel.setMaximumWidth(800)
        outer.addWidget(panel, 1)
        outer.addStretch(0)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 18, 8, 12)
        layout.setSpacing(12)
        index = self.tabs.addTab(scroll, tx(tr, en))
        self._localized.append((index, tr, en, 'tab'))
        return layout

    def localized_label(self, tr, en, role='', wrap=False):
        widget = label(tx(tr, en), role, wrap)
        self._localized.append((widget, tr, en, 'text'))
        return widget

    def localized_button(self, tr, en, callback, role=''):
        widget = button(tx(tr, en), callback, role)
        self._localized.append((widget, tr, en, 'text'))
        return widget

    def localized_check(self, tr, en):
        widget = QCheckBox(tx(tr, en))
        self._localized.append((widget, tr, en, 'text'))
        return widget

    def localized_combo(self, options):
        widget = combo([(tx(tr, en), value) for tr, en, value in options])
        self._combos.append((widget, options))
        return widget

    def update_preferences(self):
        """Translate in place without losing the active tab or pending edits."""
        for widget, tr, en, kind in self._localized:
            if kind == 'tab':
                self.tabs.setTabText(widget, tx(tr, en))
            elif kind == 'accessible':
                widget.setAccessibleName(tx(tr, en))
            else:
                widget.setText(tx(tr, en))
        for widget, options in self._combos:
            for tr, en, value in options:
                widget.setItemText(widget.findData(value), tx(tr, en))
        for i in range(self.sort.count()):
            self.sort.setItemText(i, text(self.sort.itemData(i)))
        self.version_label.setText(txf('Sürüm {0} · MIT', 'Version {0} · MIT', APP_VERSION))
        self.update_card_preview()

    def update_card_preview(self, *_):
        from book_card import BookCard
        from reading_ui import CARD_SIZES
        from theme import stylesheet
        chosen = self.theme.currentData()
        theme = ('Dark' if QApplication.instance().styleHints().colorScheme() == Qt.ColorScheme.Dark else 'Light') if chosen == 'System' else chosen
        if theme not in ('Light', 'Dark'):
            theme = self.app.theme
        if self.preview_card is not None:
            self.preview_layout.removeWidget(self.preview_card)
            self.preview_card.hide()
            self.preview_card.deleteLater()
        book = {'id': 'preview', 'title': tx('Örnek kitap', 'Sample book'), 'author': tx('Örnek yazar', 'Sample author'),
                'cover': 'default', 'reading_status': 'in_progress', 'rating': 4,
                'reading': {'format': 'print', 'total_pages': 240, 'sessions': [{'page': 96}]}}
        self.preview_card = BookCard(book, theme, lambda *_: None, parent=self.preview_host,
                                     mode=self.mode.currentData() or 'standard', animations=False)
        self.preview_card.set_card_width(CARD_SIZES.get(self.size.currentData(), 180))
        self.preview_card.setStyleSheet(stylesheet(theme))
        self.preview_card.cover.setEnabled(False)
        self.preview_card.title.setEnabled(False)
        self.preview_layout.addWidget(self.preview_card, 0, Qt.AlignLeft)

    def load_values(self):
        """Restore saved preferences, without navigating away from Settings."""
        for widget, value in ((self.theme, self.app.theme_preference), (self.language, get_language()),
                              (self.size, self.app.card_size), (self.mode, self.app.card_mode),
                              (self.sort, self.app.default_sort), (self.start_page,self.app.start_page)):
            set_combo(widget, value)
        self.animations.setChecked(self.app.animations)
        self.remember.setChecked(self.app.remember_view)
        self.recent.setChecked(self.app.remember_recent)
        self.auto.setChecked(setting_bool(self.app.settings, 'automatic_backup'))
        self.update_card_preview()

    def apply(self):
        self.app.apply_settings(self)
        self.load_values()
        self.app.statusBar().showMessage(tx('Ayarlar kaydedildi.', 'Settings saved.'), 4000)

    def backup(self):
        from datetime import datetime
        name = str(Path.home() / f'Shelfy-backup-{datetime.now():%Y-%m-%d}.zip')
        path, _ = QFileDialog.getSaveFileName(self, tx('Kütüphaneyi yedekle', 'Back up library'), name, 'ZIP (*.zip)')
        if not path:
            return
        if not path.lower().endswith('.zip'):
            path += '.zip'
        if self.app.jobs.busy:
            localized_notice(self, tx('Yedekleme', 'Backup'), tx('Başka bir yerel işlem devam ediyor.', 'Another local operation is running.'))
            return
        try:
            snapshot = backup_snapshot(self.app.db)
        except Exception as error:
            localized_notice(self, tx('Yedekleme', 'Backup'), str(error))
            return
        self.app.statusBar().showMessage(tx('Yedek hazırlanıyor…', 'Creating backup…'))
        def finished(missing, error):
            self.app.statusBar().clearMessage()
            message = str(error) if error else tx('Yedek oluşturuldu ve doğrulandı.', 'Backup created and verified.')
            if not error and missing:
                message += '\n' + txf('{0} kapak dosyası zaten eksikti.', '{0} cover files were already missing.', len(missing))
            localized_notice(self, tx('Yedekleme', 'Backup'), message)
        self.app.jobs.start(lambda: make_backup(snapshot, path), finished)

    def cleanup_covers(self):
        title = tx('Kullanılmayan kapaklar', 'Unused covers')
        if self.app.jobs.busy:
            localized_notice(self, title, tx('Başka bir yerel işlem devam ediyor.', 'Another local operation is running.'))
            return
        try:
            paths = unused_covers(self.app.db)
            if not paths:
                localized_notice(self, title, tx('Ayrılabilecek kapak bulunamadı.', 'No eligible covers found.'))
                return
            if not confirm_delete(self, title, txf('{0} kapak ayrı bir yerel klasöre taşınacak. Hiçbir dosya kalıcı silinmez.', '{0} covers will be moved to a separate local folder. No files will be permanently deleted.', len(paths)), tx('Ayır', 'Quarantine')):
                return
            if self.app.jobs.busy:
                raise ValueError(tx('Başka bir yerel işlem başladı.', 'Another local operation started.'))
            target, count = quarantine_covers(self.app.db, paths)
            message = txf('{0} kapak ayrıldı.', '{0} covers quarantined.', count) + (f'\n{target}' if target else '')
        except Exception as error:
            message = str(error)
        localized_notice(self, title, message)

    def restore(self):
        if self.app.jobs.busy:
            localized_notice(self, tx('Geri yükleme', 'Restore'), tx('Başka bir yerel işlem devam ediyor.', 'Another local operation is running.'))
            return
        path, _ = QFileDialog.getOpenFileName(self, tx('Yedeği seç', 'Choose backup'), str(Path(self.app.db.data_folder) / 'backups'), 'ZIP (*.zip)')
        if not path or not confirm_delete(self, tx('Kütüphaneyi geri yükle', 'Restore library'),
                tx('Mevcut kütüphane yedeklenip seçilen arşivle değiştirilecek. Devam edilsin mi?', 'Your current library will be backed up and replaced by the selected archive. Continue?'), tx('Geri yükle', 'Restore')):
            return
        if self.app.jobs.busy:
            localized_notice(self, tx('Geri yükleme', 'Restore'), tx('Başka bir yerel işlem başladı.', 'Another local operation started.'))
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            recovery, missing = restore_backup(self.app.db, path)
        except Exception as error:
            message = str(error)
        else:
            self.app.after_restore()
            message = tx('Kütüphane geri yüklendi. Önceki verilerin yedeği:', 'Library restored. Previous library backup:') + '\n' + str(recovery)
            if missing:
                message += '\n' + txf('{0} kapak arşivde eksikti.', '{0} covers were missing in the archive.', len(missing))
        finally:
            QApplication.restoreOverrideCursor()
        localized_notice(self, tx('Geri yükleme', 'Restore'), message)

    def library_review(self):
        from library_health_ui import LibraryHealthDialog
        LibraryHealthDialog(self.app).exec()

    def deleted_books(self):
        from refined_ui import DeletedBooksDialog
        DeletedBooksDialog(self.app).exec()

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.app.db.data_folder).resolve())))

"""In-window application preferences and local data management."""
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QVBoxLayout, QHBoxLayout, QFormLayout,
                               QCheckBox, QFileDialog, QTabWidget, QWidget, QScrollArea)
from modern_ui import tx, text, label, button, combo, set_combo, divider, themed_scroll, confirm_delete, localized_notice
from collection_management_ui import SORT_KEYS, import_csv, export_csv
from backup_manager import make_backup, restore_backup
from library_features import APP_VERSION
from translations import get_language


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
        self.language = combo([('Türkçe', 'TR'), ('English', 'EN')])
        self.size = self.localized_combo([('Küçük', 'Small', 'small'), ('Orta', 'Medium', 'medium'), ('Büyük', 'Large', 'large')])
        self.mode = self.localized_combo([('Minimal', 'Minimal', 'minimal'), ('Standart', 'Standard', 'standard'), ('Detaylı', 'Detailed', 'detailed')])
        self.sort = combo([(text(k), k) for k in SORT_KEYS])
        for tr, en, widget in [('Tema', 'Theme', self.theme), ('Dil', 'Language', self.language),
                               ('Kart boyutu', 'Card size', self.size), ('Kart görünümü', 'Card appearance', self.mode),
                               ('Varsayılan sıralama', 'Default sorting', self.sort)]:
            field = self.localized_label(tr, en)
            field.setBuddy(widget)
            widget.setAccessibleName(tx(tr, en))
            self._localized.append((widget, tr, en, 'accessible'))
            form.addRow(field, widget)
        layout.addLayout(form)
        layout.addWidget(divider())
        layout.addWidget(self.localized_label('Kütüphane deneyimi', 'Library experience', 'section'))
        self.animations = self.localized_check('Kart animasyonlarını kullan', 'Enable card animations')
        self.remember = self.localized_check('Son kapak / tablo görünümünü hatırla', 'Remember last cover / table view')
        layout.addWidget(self.animations)
        layout.addWidget(self.remember)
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
        layout.addWidget(self.localized_label('CSV aktarımı', 'CSV transfer', 'section'))
        row = QHBoxLayout()
        row.addWidget(self.localized_button('CSV içe aktar', 'Import CSV', lambda: import_csv(parent)))
        row.addWidget(self.localized_button('CSV dışa aktar', 'Export CSV', lambda: export_csv(parent)))
        layout.addLayout(row)
        layout.addStretch(1)

        layout = self.add_tab('Hakkında', 'About')
        layout.addWidget(label('Shelfy Digital Library', 'dialogTitle'))
        layout.addWidget(self.localized_label(f'Sürüm {APP_VERSION} · MIT', f'Version {APP_VERSION} · MIT', 'muted'))
        layout.addWidget(self.localized_label('Ücretsiz, açık kaynaklı kişisel kütüphane.', 'A free, open-source personal library.', 'muted', True))
        layout.addWidget(button('GitHub', lambda: QDesktopServices.openUrl(QUrl('https://github.com/lemancaliskan/Shelfy-Digital-Library'))), 0, Qt.AlignLeft)
        layout.addWidget(divider())
        layout.addWidget(self.localized_label('Klavye kısayolları', 'Keyboard shortcuts', 'section'))
        shortcuts = QFormLayout()
        shortcuts.setSpacing(8)
        for key, tr, en in [('Ctrl+N', 'Kitap ekle', 'Add book'), ('Ctrl+F', 'Ara', 'Search'),
                            ('Ctrl+L', 'Koleksiyon oluştur', 'Create collection'), ('Esc', 'Filtreleri temizle', 'Clear filters')]:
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

    def load_values(self):
        """Restore saved preferences, without navigating away from Settings."""
        for widget, value in ((self.theme, self.app.theme_preference), (self.language, get_language()),
                              (self.size, self.app.card_size), (self.mode, self.app.card_mode),
                              (self.sort, self.app.default_sort)):
            set_combo(widget, value)
        self.animations.setChecked(self.app.animations)
        self.remember.setChecked(self.app.remember_view)
        self.auto.setChecked(setting_bool(self.app.settings, 'automatic_backup'))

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
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            missing = make_backup(self.app.db, path)
        except Exception as error:
            message = str(error)
        else:
            message = tx('Yedek oluşturuldu ve doğrulandı.', 'Backup created and verified.')
            if missing:
                message += '\n' + tx(f'{len(missing)} kapak dosyası zaten eksikti.', f'{len(missing)} cover files were already missing.')
        finally:
            QApplication.restoreOverrideCursor()
        localized_notice(self, tx('Yedekleme', 'Backup'), message)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, tx('Yedeği seç', 'Choose backup'), str(Path(self.app.db.data_folder) / 'backups'), 'ZIP (*.zip)')
        if not path or not confirm_delete(self, tx('Kütüphaneyi geri yükle', 'Restore library'),
                tx('Mevcut kütüphane yedeklenip seçilen arşivle değiştirilecek. Devam edilsin mi?', 'Your current library will be backed up and replaced by the selected archive. Continue?'), tx('Geri yükle', 'Restore')):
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
                message += '\n' + tx(f'{len(missing)} kapak arşivde eksikti.', f'{len(missing)} covers were missing in the archive.')
        finally:
            QApplication.restoreOverrideCursor()
        localized_notice(self, tx('Geri yükleme', 'Restore'), message)

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.app.db.data_folder).resolve())))

"""Shelfy main window, navigation and library actions."""
from tooltip_security import safe_tooltip
import sys
import os
import uuid
from collections import Counter
from pathlib import Path
from PySide6.QtCore import Qt, QSettings, QSize, QTimer, QLockFile, QLocale
from PySide6.QtGui import QIcon, QShortcut, QKeySequence, QPixmapCache
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QScrollArea, QLabel, QTableWidgetItem, QStackedWidget, QDialog, QCheckBox, QMenu, QToolTip, QFileDialog, QSpinBox, QInputDialog, QStatusBar
from data_manager import JSONManager, filter_books, is_favorite, normalize, get_base_path
from theme import ROOT, stylesheet, apply_palette
from modern_ui import txf, tx, text, label, button, combo, set_combo, ui_icon, with_icon, themed_scroll, divider, dialog_footer, confirm_delete, localized_notice, exec_action_menu, fit_normal_window
from book_card import BookCard, cover_pixmap, GRID_GAP, card_rows
from reading_ui import ReadingInsights, CARD_SIZES, CARD_MODES
from reading_features import progress_of, resets_progress
from book_dialog import BookDialog
from library_view import build_sidebar, build_main_area, loan_tabs
from translations import set_language, get_language, LANGUAGE_CODES, format_book_count, locale_name, format_ui_integer

from library_features import APP_VERSION, canonical
from book_details import BookDetails
from collection_dialog import SmartCollectionDialog
from bulk_dialog import BulkDialog
from collection_features import ownership_of, loan_of, overdue
from collection_management_ui import (LoanDialog, ownership_caption, date_caption, filter_fields, filter_options, SORT_KEYS)
from settings_ui import SettingsPage, setting_bool
from backup_manager import automatic_backup, restore_backup, restore_json_backup
from refinement_tools import tag_choices, adjacent_book, backup_snapshot
from refinement_widgets import CardDrag
from local_jobs import LocalJobs
from organization import series_groups, series_number
from organization_ui import OrganizationPage, ExistingBooksDialog, series_summary
from library_navigation_ui import ReadingHome, SearchDialog, QueueDialog
from library_tools import queue_books
PAGE_SIZE = 48
SHELF_PAGE_SIZE = 24
PIXMAP_CACHE_KIB = 24 * 1024


class App(QMainWindow):
    def __init__(self, db=None):
        super().__init__()
        # Bounded shared Qt cache: roughly two pages of medium cover pixmaps.
        QPixmapCache.setCacheLimit(PIXMAP_CACHE_KIB)
        # Optional isolated preview, used only when explicitly requested.
        # The normal Windows preferences and startup flow stay unchanged.
        if os.environ.get('SHELFY_PREVIEW') == '1':
            profile = Path(get_base_path()) / 'data' / 'preview-settings.ini'
            profile.parent.mkdir(parents=True, exist_ok=True)
            self.settings = QSettings(str(profile), QSettings.IniFormat)
            if not self.settings.contains('automatic_backup'):
                self.settings.setValue('automatic_backup', False)
        else:
            self.settings = QSettings('Shelfy', 'DigitalLibrary')
        self.theme_preference = self.settings.value('theme', 'Light')
        if self.theme_preference not in ('Light', 'Dark', 'System'):
            self.theme_preference = 'Light'
        self.theme = self.resolve_theme()
        self.animations = setting_bool(self.settings, 'animations')
        self.remember_view = setting_bool(self.settings, 'remember_view')
        self.default_sort = self.settings.value('default_sort', 'sort_newest')
        if self.default_sort not in SORT_KEYS:
            self.default_sort = 'sort_newest'
        lang = self.settings.value('language', 'TR')
        set_language(lang)
        from text_context_menu import install_text_context_menus
        install_text_context_menus(QApplication.instance())
        QLocale.setDefault(QLocale(locale_name()))
        self.view = self.settings.value('view', 'grid') if self.remember_view else 'grid'
        self.view = self.view if self.view in ('grid', 'table', 'shelf') else 'grid'
        self.start_page = self.settings.value('start_page','library')
        self.remember_recent = setting_bool(self.settings,'remember_recent',False)
        raw_recent = self.settings.value('recent_ids',[])
        self.recent_ids = [x for x in raw_recent if isinstance(x,str)][:20] if isinstance(raw_recent,list) and self.remember_recent else []
        self.card_size = self.settings.value('card_size', 'medium')
        self.card_size = self.card_size if self.card_size in CARD_SIZES else 'medium'
        self.card_mode = self.settings.value('card_mode', 'standard')
        self.card_mode = self.card_mode if self.card_mode in CARD_MODES else 'standard'
        self.db = db if db is not None else JSONManager()
        self.db.validate_storage()
        self.scope = ('all', '')
        self.query = ''
        self.filters = {key: '' for key, _ in filter_fields()}
        self.sort = self.default_sort
        self.page = 0
        self.cards = []
        self.columns = 0
        self.card_width = 0
        self.shown = []
        self.selecting = False
        self.selected_ids = set()
        self._rendering_table = False
        self._building = False
        self._closing = False
        self.drag_token = uuid.uuid4().hex
        self.jobs = LocalJobs(self)
        self.filters_expanded = False
        self.setWindowIcon(QApplication.instance().windowIcon())
        self.setMinimumSize(920, 640)
        self.resize(1240, 820)
        geometry = self.settings.value('geometry')
        if geometry:
            try:
                self.restoreGeometry(geometry)
            except (TypeError, ValueError):
                pass
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(180)
        self.search_timer.timeout.connect(self.refresh)
        self.resize_timer = QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.setInterval(60)
        self.resize_timer.timeout.connect(self.reflow)
        self._shell = QStackedWidget(self)
        self._shell.setObjectName('canvas')
        self.setCentralWidget(self._shell)
        self._build_ui()
        if self.start_page == 'home':
            self.open_home()
        QApplication.instance().styleHints().colorSchemeChanged.connect(self.system_theme_changed)
        for key, callback in [('Ctrl+N', self.add_book), ('Ctrl+F', self.focus_search), ('Ctrl+K', self.open_global_search), ('Ctrl+L', self.create_list), ('Escape', self.clear_current_filters)]:
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(callback)

    def statusBar(self):
        """Local notifications belong to the content column, not the sidebar."""
        return self._content_status

    def closeEvent(self, event):
        if self.jobs.busy:
            self.statusBar().showMessage(tx('Yerel işlem devam ediyor; bitince kapatabilirsin.', 'A local operation is running; close when it finishes.'), 5000)
            event.ignore()
            return
        super().closeEvent(event)
        if not event.isAccepted():
            return
        self._closing = True
        self.jobs.shutdown()
        if hasattr(self, 'backup_timer'):
            self.backup_timer.stop()
        self.search_timer.stop()
        self.resize_timer.stop()
        if hasattr(self,'shelf_view'):
            self.shelf_view._resize.stop()
        if hasattr(self,'table'):
            self.table._fit_timer.stop()
        for shortcut in self.findChildren(QShortcut):
            shortcut.setEnabled(False)
        self.settings.setValue('geometry', self.saveGeometry())
        self.settings.sync()

    def values(self, key, category=None):
        return sorted(
            {str(b.get(key)) for b in self.db.get_all_books() if b.get(key) and (not category or b.get('category') == category)},
            key=normalize
        )

    def _build_ui(self):
        """Create the persistent interface once; preferences update it in place."""
        self.search_timer.stop()
        self.resize_timer.stop()
        QToolTip.hideText()
        was_enabled = self.updatesEnabled()
        self.setUpdatesEnabled(False)
        try:
            self._build_contents()
            root = self._shell.currentWidget()
            def restore_scroll():
                if not self._closing and self._shell.currentWidget() is root:
                    self.reflow()
                    (self.scroll if self.view == 'grid' else self.shelf_view if self.view == 'shelf' else self.table).verticalScrollBar().setValue(0)
            QTimer.singleShot(0, restore_scroll)
        finally:
            self._building = False
            self.setUpdatesEnabled(was_enabled)

    def _build_contents(self):
        self._building = True
        self.setWindowTitle(text('app_title'))
        apply_palette(self.theme)
        self.setStyleSheet(stylesheet(self.theme))
        root = QWidget(self._shell)
        root.setObjectName('canvas')
        root.hide()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(build_sidebar(self))
        self.content_pages = QStackedWidget(root)
        self.library_page = build_main_area(self)
        self.insights_page = ReadingInsights(self)
        self.content_pages.addWidget(self.library_page)
        self.content_pages.addWidget(self.insights_page)
        self.settings_page = SettingsPage(self)
        self.content_pages.addWidget(self.settings_page)
        self.collections_page = OrganizationPage(self, 'collections')
        self.series_page = OrganizationPage(self, 'series')
        self.content_pages.addWidget(self.collections_page)
        self.content_pages.addWidget(self.series_page)
        self.home_page = ReadingHome(self)
        self.content_pages.addWidget(self.home_page)
        # Keep the sidebar full height even after showing a status message.
        content = QWidget(root)
        content.setObjectName('canvas')
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self.content_pages, 1)
        self._content_status = QStatusBar(content)
        self._content_status.setObjectName('contentStatus')
        self._content_status.setSizeGripEnabled(False)
        self._content_status.messageChanged.connect(
            lambda message: self._content_status.setVisible(bool(message)))
        content_layout.addWidget(self._content_status)
        self._content_status.hide()
        layout.addWidget(content, 1)
        self._shell.addWidget(root)
        self._shell.setCurrentWidget(root)
        self.cards = []
        self._card_pool = []
        self._card_context = None
        self.columns = 0
        self._filter_columns = 0
        self._building = False
        self.rebuild_lists()
        self.refresh()
        self.reflow_filters()

    def _tiny_toggle_icon(self, expanded):
        suffix = 'dark' if self.theme == 'Dark' else 'light'
        return QIcon(str(ROOT/'assets'/f"toggle_{'up' if expanded else 'down'}_{suffix}.svg"))

    def toggle_filters(self, expanded):
        self.filters_expanded = bool(expanded)
        self.filter_panel.setVisible(self.filters_expanded)
        self.update_filter_toggle()
        self.resize_timer.start()

    def update_filter_toggle(self):
        active = sum(bool(v) for v in self.filters.values())
        caption = tx('Filtreler', 'Filters') + (f' ({active})' if active else '')
        self.filter_toggle.setText(caption)
        self.filter_toggle.setIcon(self._tiny_toggle_icon(self.filters_expanded))
        self.filter_toggle.setIconSize(QSize(14, 14))
        self.filter_toggle.setAccessibleName(caption)
        self.active_filter_label.setText(txf('{0} aktif filtre', '{0} active filters', active) if active else '')
        self.active_filter_label.setVisible(bool(active))
        self.clear_active.setVisible(bool(active))
        signature = (get_language(), tuple((k, self.filter_widgets[k].currentText()) for k, v in self.filters.items() if v))
        if hasattr(self, 'chip_layout') and getattr(self, '_chip_signature', None) != signature:
            self._chip_signature = signature
            while self.chip_layout.count():
                item = self.chip_layout.takeAt(0)
                if item.widget():
                    item.widget().hide()
                    item.widget().deleteLater()
            captions = dict(filter_fields())
            for key, value in self.filters.items():
                if not value:
                    continue
                caption = self.filter_widgets[key].currentText()
                chip = button(f'{captions[key]}: {caption}  ×', lambda checked=False, k=key: self.remove_filter(k), 'filterChip')
                chip.setToolTip(safe_tooltip(tx('Bu filtreyi kaldır', 'Remove this filter')))
                self.chip_layout.addWidget(chip)
            self.chip_layout.addStretch(1)
            self.chip_scroll.setVisible(bool(active))

    def remove_filter(self, key):
        self.filters[key] = ''
        if key == 'category':
            self.filters['subcategory'] = ''
        self.selected_ids.clear()
        self.page = 0
        self.refresh()

    def add_to_collection(self, ids, name):
        if self._closing:
            return
        if self.operation(lambda: self.db.bulk_update(ids, collection=name)):
            self.refresh()
            self.statusBar().showMessage(tx('Koleksiyona eklendi.', 'Added to collection.'), 3000)

    def rebuild_lists(self):
        # Retained as an internal compatibility hook; only refresh the visible index.
        if self.content_pages.currentWidget() is self.collections_page:
            self.collections_page.refresh()
        elif self.content_pages.currentWidget() is self.series_page:
            self.series_page.refresh()

    def open_home(self):
        self.content_pages.setCurrentWidget(self.home_page)
        self.update_navigation()
        self.home_page.refresh()

    def open_global_search(self):
        dialog = SearchDialog(self)
        if not dialog.exec() or not dialog.chosen:
            return
        kind, name, subtitle, value = dialog.chosen
        if kind == 'book':
            book = next((b for b in self.db.get_books_for_display() if b['id']==value),None)
            if book: self.open_book(book)
        elif kind == 'author':
            self.select_metric('all')
            self.filters['author'] = value
            self.refresh()
        else:
            self.select_scope(kind,value)

    def open_intelligence(self, anchor=None):
        from library_intelligence_ui import IntelligenceDialog
        dialog = IntelligenceDialog(self, anchor)
        try:
            chosen = dialog.chosen if dialog.exec() else None
        finally:
            dialog.deleteLater()
        if not chosen:
            return
        kind, value = chosen
        if kind == 'book':
            book = next((b for b in self.db.get_books_for_display() if b['id'] == value), None)
            if book: self.open_book(book)
        elif kind == 'collection':
            # Open existing editable preview; nothing persists without Save.
            self.smart_collection_dialog({'rules': value})

    def open_queue(self):
        dialog = QueueDialog(self)
        if dialog.exec() and self.operation(lambda:self.db.save_reading_queue([b['id'] for b in dialog.books])):
            self.refresh(reuse_cards=True)

    def toggle_queue(self,book):
        ids = [b['id'] for b in queue_books(self.db.get_all_books())]
        if book['id'] in ids: ids.remove(book['id'])
        elif book.get('reading_status') != 'read': ids.append(book['id'])
        else: return
        if self.operation(lambda:self.db.save_reading_queue(ids)):
            self.refresh(reuse_cards=True)
            self.statusBar().showMessage(tx('Okuma kuyruğu güncellendi.','Reading queue updated.'),3000)

    def open_collections(self):
        self.content_pages.setCurrentWidget(self.collections_page)
        self.update_navigation()
        self.collections_page.refresh()

    def open_series(self):
        self.content_pages.setCurrentWidget(self.series_page)
        self.update_navigation()
        self.series_page.refresh()

    def back_to_organization(self):
        if self.scope[0] == 'series':
            self.open_series()
        else:
            self.open_collections()

    def choose_drop_collection(self, ids):
        if self._closing:
            return
        names = self.db.get_custom_lists()
        if not names:
            localized_notice(self, text('warning'), tx('Önce manuel koleksiyon oluştur.', 'Create a manual collection first.'))
            return
        name, ok = QInputDialog.getItem(self, tx('Koleksiyona ekle', 'Add to collection'), tx('Manuel koleksiyon seç', 'Choose a manual collection'), names, 0, False)
        if ok and name in names:
            self.add_to_collection(ids, name)

    def pick_collection_books(self, name):
        dlg = ExistingBooksDialog(self, name)
        if dlg.exec():
            self.add_to_collection(dlg.selected_ids, name)
        dlg.deleteLater()

    def select_metric(self, key):
        # Counts represent the entire library, so reset all search/filter constraints.
        self.select_scope(key)
        self.clear_filters()

    def select_loan_tab(self, name):
        if name in self.loan_tab_buttons:
            self.select_scope('loans', name)

    def select_scope(self, key, name=''):
        if key in ('borrowed', 'borrowed_in'):
            key, name = 'loans', 'loaned_out' if key == 'borrowed' else 'borrowed_in'
        returning = self.content_pages.currentWidget() is not self.library_page
        previous = self.scope
        self.content_pages.setCurrentWidget(self.library_page)
        if returning and previous == (key, name):
            self.update_navigation()
            self.refresh(reuse_cards=True)
            self.resize_timer.start()
            return
        self.selected_ids.clear()
        self.scope = (key, name)
        if key in ('series', 'list', 'smart'):
            self.filters = {k: '' for k in self.filters}
            self.query = ''
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        else:
            for field in ('status', 'stock', 'loan_due'):
                self.filters[field] = ''
        if key == 'series' or (previous[0] == 'series' and self.sort == 'sort_series'):
            self.sort = 'sort_series' if key == 'series' else self.default_sort
            self.sort_combo.blockSignals(True)
            set_combo(self.sort_combo, self.sort)
            self.sort_combo.blockSignals(False)
        self.page = 0
        self.refresh()
        if returning:
            self.resize_timer.start()

    def search_changed(self, value):
        if self._closing:
            return
        self.selected_ids.clear()
        self.query = value
        self.page = 0
        self.search_timer.start()

    def sort_changed(self, *_):
        self.sort = self.sort_combo.currentData()
        self.page = 0
        self.refresh()

    def filter_changed(self, key):
        if self._building:
            return
        self.selected_ids.clear()
        self.filters[key] = self.filter_widgets[key].currentData() or ''
        if key == 'category':
            self.filters['subcategory'] = ''
        self.page = 0
        self.refresh()

    def clear_current_filters(self):
        current = self.content_pages.currentWidget()
        if current in (self.collections_page, self.series_page):
            current.search.clear()
            current.set_mode('all')
        elif current is self.library_page:
            if self.selecting:
                self.finish_selection()
            else:
                self.clear_filters()

    def clear_filters(self):
        self.selected_ids.clear()
        self.filters = {k: '' for k in self.filters}
        self.query = ''
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.page = 0
        self.refresh()

    def toggle_theme(self):
        self.theme = 'Dark' if self.theme == 'Light' else 'Light'
        self.theme_preference = self.theme
        self.settings.setValue('theme', self.theme_preference)
        set_combo(self.settings_page.theme, self.theme_preference)
        self.update_preferences_in_place()

    def show_language_menu(self):
        from language_menu import LanguageMenu
        menu = LanguageMenu(self, self.lang_btn, self.theme)
        try:
            menu.open_at_anchor()
            selected = menu.selected_code
        finally:
            menu.deleteLater()
        if selected is not None:
            self.change_language(selected)

    def change_language(self, code):
        if code not in LANGUAGE_CODES or code == get_language():
            return
        set_language(code)
        QLocale.setDefault(QLocale(locale_name()))
        self.settings.setValue('language', code)
        self.settings.sync()
        set_combo(self.settings_page.language, code)
        self.update_preferences_in_place()

    def toggle_language(self):
        # Compatibility for existing TR/EN callers; the visible button opens a menu.
        self.change_language('EN' if get_language() == 'TR' else 'TR')

    def update_footer(self):
        self.footer_brand.setText(tx('Shelfy Dijital Kütüphane', 'Shelfy Digital Library'))
        self.footer_version.setText(f"{tx('Sürüm', 'Version')} {APP_VERSION}")

    def update_preferences_in_place(self):
        """Do not rebuild, detach or show a window when changing preferences."""
        self.search_timer.stop()
        self.resize_timer.stop()
        QToolTip.hideText()
        was_enabled = self.updatesEnabled()
        self.setUpdatesEnabled(False)
        self._building = True
        try:
            self.setWindowTitle(text('app_title'))
            apply_palette(self.theme)
            self.setStyleSheet(stylesheet(self.theme))
            def tip(widget, value):
                widget.setToolTip(safe_tooltip(value))
                widget.setAccessibleName(value)
            def icon(widget, name, white=False):
                widget.setIcon(ui_icon(name, self.theme, white))
            self.library_label.setText(tx('KÜTÜPHANE', 'LIBRARY'))
            self.home_btn.setText(tx('Okuma alanım','My reading space'))
            icon(self.home_btn,'home')
            icon(self.shelf_btn,'shelf')
            icon(self.global_search_btn,'search')
            tip(self.global_search_btn,tx('Hızlı arama (Ctrl+K)','Quick search (Ctrl+K)'))
            tip(self.shelf_btn,tx('Kitaplık görünümü','Shelf view'))
            self.shelf_view.update_preferences()
            captions = {'all': tx('Tüm kitaplar', 'All books'), 'in_progress': text('in_progress'),
                      'unread': text('unread'), 'read': text('read'), 'favorites': tx('Favoriler', 'Favorites'),
                      'loans': tx('Ödünç durumu', 'Loan status'), 'wishlist': text('wishlist')}
            for (key, name), b in self.nav.items():
                if key in ('list', 'smart'):
                    icon(b, 'collection' if key == 'list' else 'filter')
                else:
                    b.setText(captions[key])
                    icon(b, 'borrowed' if key == 'loans' else key)
            for key, caption in loan_tabs():
                self.loan_tab_buttons[key].setText(caption)
            self.collections_btn.setText(tx('Koleksiyonlar', 'Collections'))
            icon(self.collections_btn, 'collection')
            tip(self.collections_btn, tx('Kitabı buraya bırakıp koleksiyon seç', 'Drop books here to choose a collection'))
            self.series_btn.setText(tx('Seriler', 'Series'))
            icon(self.series_btn, 'series')
            self.collections_page.update_preferences()
            self.series_page.update_preferences()
            icon(self.theme_btn, 'sun' if self.theme == 'Dark' else 'moon')
            self.theme_btn.setAccessibleName(tx('Açık tema', 'Light theme') if self.theme == 'Dark' else tx('Koyu tema', 'Dark theme'))
            icon(self.lang_btn, 'language')
            self.lang_btn.setText(get_language())
            self.lang_btn.setAccessibleName(tx('Dil seçimi', 'Language selector'))
            self.update_footer()
            self.insights_btn.setText(tx('Okuma istatistikleri', 'Reading insights'))
            icon(self.insights_btn, 'insights')
            self.settings_btn.setText(tx('Ayarlar', 'Settings'))
            icon(self.settings_btn, 'settings')
            self.select_btn.setText(tx('Seç', 'Select'))
            self.smart_edit.setText(tx('Kurallar', 'Rules'))
            self.select_page_btn.setText(tx('Bu sayfayı seç', 'Select page'))
            self.bulk_edit_btn.setText(tx('Düzenle', 'Edit'))
            self.bulk_delete_btn.setText(tx('Sil', 'Delete'))
            self.undo_btn.setText(tx('Geri al', 'Undo'))
            icon(self.undo_close, 'close')
            tip(self.undo_close, tx('Bildirimi kapat', 'Dismiss notification'))
            icon(self.undo_reopen, 'undo')
            tip(self.undo_reopen, tx('Son silme bildirimini göster', 'Show last deletion'))
            self.insights_page.update_preferences()
            self.settings_page.update_preferences()
            self.rebuild_lists()
            icon(self.journal_btn, 'journal')
            tip(self.journal_btn, tx('Notlar ve alıntılar', 'Notes & quotes'))
            self.add_btn.setText(text('add_book'))
            icon(self.add_btn, 'plus', True)
            tip(self.add_btn, tx('Kitap ekle (Ctrl+N)', 'Add book (Ctrl+N)'))
            self.metric_captions = {'all': tx('kitap', 'books'), 'in_progress': tx('okunuyor', 'reading'),
                                  'read': tx('okundu', 'read'), 'unread': tx('okunacak', 'to read')}
            for key, metric in self.metrics.items():
                icon(metric, key)
            self.search.setPlaceholderText(tx('Kütüphanende ara…', 'Search your library…'))
            self.search_action.setIcon(ui_icon('search', self.theme))
            self.search.setAccessibleName(text('search_placeholder'))
            self.search.setToolTip(safe_tooltip(tx(
                'Kitap, yazar, ISBN, seri, etiket, not ve alıntı ara (Ctrl+F)',
                'Search titles, authors, ISBNs, series, tags, notes and quotes (Ctrl+F)'
            )))
            self.sort_combo.blockSignals(True)
            try:
                for i in range(self.sort_combo.count()):
                    self.sort_combo.setItemText(i, text(self.sort_combo.itemData(i)))
            finally:
                self.sort_combo.blockSignals(False)
            self.sort_combo.setAccessibleName(text('sort_by'))
            tip(self.filter_toggle, tx('Filtreleri aç/kapat', 'Expand or collapse filters'))
            icon(self.grid_btn, 'grid')
            tip(self.grid_btn, tx('Kapak görünümü', 'Cover view'))
            icon(self.table_btn, 'table')
            tip(self.table_btn, tx('Tablo görünümü', 'Table view'))
            self.table.horizontalHeader().setToolTip(safe_tooltip(tx('Sütunları seçmek için sağ tıklayın', 'Right-click to choose columns')))
            for key, name in filter_fields():
                self.filter_labels[key].setText(name)
                self.filter_widgets[key].setAccessibleName(name)
            for b in (self.filter_clear, self.clear_active):
                b.setText(tx('Temizle', 'Clear'))
            self.save_filter_collection.setText(tx('Koleksiyon olarak kaydet', 'Save as collection'))
            self.list_delete.setText(tx('Listeyi sil', 'Delete list'))
            self.table.setHorizontalHeaderLabels([tx('Kitap', 'Book'), tx('Yazar', 'Author'), tx('Kategori', 'Category'), tx('Durum', 'Status'), tx('Dil', 'Language'), tx('Sahiplik', 'Ownership')])
            self.empty_emblem.setPixmap(ui_icon('in_progress', self.theme).pixmap(QSize(42, 42)))
            tip(self.prev, tx('Önceki sayfa', 'Previous page'))
            tip(self.next, tx('Sonraki sayfa', 'Next page'))
            for card in self._card_pool:
                card.update_preferences(self.theme)
            if self._card_context is not None:
                self._card_context = (self.theme, get_language(), *self._card_context[2:])
            self._building = False
            self.refresh(reuse_cards=True)
        finally:
            self._building = False
            self.setUpdatesEnabled(was_enabled)
            QToolTip.hideText()
        self.resize_timer.start()

    def open_insights(self):
        self.content_pages.setCurrentWidget(self.insights_page)
        self.update_navigation()
        self.insights_page.refresh()

    def focus_search(self):
        current = self.content_pages.currentWidget()
        if current in (self.collections_page, self.series_page):
            current.search.setFocus()
            return
        self.content_pages.setCurrentWidget(self.library_page)
        self.update_navigation()
        self.search.setFocus()
        self.resize_timer.start()

    def update_navigation(self):
        showing_library = self.content_pages.currentWidget() is self.library_page
        self.home_btn.setChecked(self.content_pages.currentWidget() is self.home_page)
        self.insights_btn.setChecked(self.content_pages.currentWidget() is self.insights_page)
        self.settings_btn.setChecked(self.content_pages.currentWidget() is self.settings_page)
        self.collections_btn.setChecked(self.content_pages.currentWidget() is self.collections_page or (showing_library and self.scope[0] in ('list', 'smart')))
        self.series_btn.setChecked(self.content_pages.currentWidget() is self.series_page or (showing_library and self.scope[0] == 'series'))
        active_scope = ('loans', '') if self.scope[0] == 'loans' else self.scope
        for key, nav in self.nav.items():
            nav.setChecked(showing_library and key == active_scope)
        self.loan_tabs_panel.setVisible(self.scope[0] == 'loans')
        for key, tab in self.loan_tab_buttons.items():
            tab.setChecked(self.scope == ('loans', key))

    def resolve_theme(self):
        if self.theme_preference == 'System':
            return 'Dark' if QApplication.instance().styleHints().colorScheme() == Qt.ColorScheme.Dark else 'Light'
        return self.theme_preference

    def system_theme_changed(self, *_):
        if not self._closing and self.theme_preference == 'System':
            theme = self.resolve_theme()
            if theme != self.theme:
                self.theme = theme
                self.update_preferences_in_place()

    def open_settings(self):
        self.content_pages.setCurrentWidget(self.settings_page)
        self.update_navigation()

    def apply_settings(self, dialog):
        self.theme_preference = dialog.theme.currentData()
        self.theme = self.resolve_theme()
        set_language(dialog.language.currentData())
        QLocale.setDefault(QLocale(locale_name()))
        self.animations = dialog.animations.isChecked()
        self.remember_view = dialog.remember.isChecked()
        self.start_page = dialog.start_page.currentData()
        self.remember_recent = dialog.recent.isChecked()
        self.settings.setValue('start_page',self.start_page)
        self.settings.setValue('remember_recent',self.remember_recent)
        if not self.remember_recent:
            self.recent_ids = []
            self.settings.remove('recent_ids')
        self.card_size = dialog.size.currentData()
        self.card_mode = dialog.mode.currentData()
        self.default_sort = dialog.sort.currentData()
        self.sort = self.default_sort
        self.sort_combo.blockSignals(True)
        set_combo(self.sort_combo, self.sort)
        self.sort_combo.blockSignals(False)
        for key, value in {'theme': self.theme_preference, 'language': get_language(), 'animations': self.animations,
                           'remember_view': self.remember_view, 'card_size': self.card_size, 'card_mode': self.card_mode,
                           'default_sort': self.default_sort, 'automatic_backup': dialog.auto.isChecked()}.items():
            self.settings.setValue(key, value)
        self.settings.sync()
        self.clear_cards()
        self.update_preferences_in_place()
        if dialog.auto.isChecked():
            self.schedule_backup()
        elif hasattr(self, 'backup_timer'):
            self.backup_timer.stop()

    def set_card_preferences(self, size, mode):
        if size not in CARD_SIZES or mode not in CARD_MODES:
            return
        self.card_size, self.card_mode = size, mode
        self.settings.setValue('card_size', size)
        self.settings.setValue('card_mode', mode)
        set_combo(self.settings_page.size, size)
        set_combo(self.settings_page.mode, mode)
        self.refresh()

    def after_restore(self):
        self.selected_ids.clear()
        self.selecting = False
        self.scope = ('all', '')
        self.query = ''
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.filters = {key: '' for key, _ in filter_fields()}
        self.page = 0
        if self.content_pages.currentWidget() is not self.settings_page:
            self.content_pages.setCurrentWidget(self.library_page)
        self.rebuild_lists()
        self.refresh()

    def schedule_backup(self):
        if not setting_bool(self.settings, 'automatic_backup') or self._closing:
            return
        if not hasattr(self, 'backup_timer'):
            self.backup_timer = QTimer(self)
            self.backup_timer.setSingleShot(True)
            self.backup_timer.timeout.connect(self.run_automatic_backup)
        self.backup_timer.start(1500)

    def run_automatic_backup(self):
        if self._closing or not setting_bool(self.settings, 'automatic_backup'):
            return
        if self.jobs.busy:
            self.backup_timer.start(30000)
            return
        def finished(result, error):
            if error:
                self.statusBar().showMessage(tx('Otomatik yedekleme başarısız: ', 'Automatic backup failed: ') + str(error), 12000)
            if not self._closing and setting_bool(self.settings, 'automatic_backup'):
                self.backup_timer.start(60 * 60 * 1000)
        try:
            snapshot = backup_snapshot(self.db)
            self.jobs.start(lambda: automatic_backup(snapshot), finished)
        except Exception as error:
            finished(None, error)

    def set_view(self, view):
        if view not in ('grid','table','shelf'):
            return
        if self.view != view:
            self.page = 0
        self.view = view
        self.settings.setValue('view', view)
        self.render()

    def update_filters(self, books):
        for key, w in self.filter_widgets.items():
            w.blockSignals(True)
            static_choices = filter_options(key)
            if static_choices is not None:
                choices = static_choices
            elif key == 'tag':
                choices = [(v, v) for v in tag_choices(books)]
            elif key == 'status':
                choices = [(text(k), k) for k in ('unread', 'in_progress', 'read')]
            else:
                values = {str(b.get(key)) for b in books if b.get(key) and (key != 'subcategory' or not self.filters['category'] or b.get('category') == self.filters['category'])}
                choices = [(v, v) for v in sorted(values, key=normalize)]
            choices = [(text('all'), '')] + choices
            # Each combo is rebuilt by this method; compare Python snapshots
            # instead of crossing the Qt boundary for every item on each search.
            if getattr(w, '_shelfy_filter_choices', None) != choices:
                w.clear()
                for n, v in choices:
                    w.addItem(n, v)
                w._shelfy_filter_choices = choices
            if w.findData(self.filters[key]) < 0:
                self.filters[key] = ''
            set_combo(w, self.filters[key])
            w.blockSignals(False)
        self.update_filter_toggle()

    def refresh(self, reuse_cards=False):
        if self._closing or self._building:
            return
        books = self.db.get_books_for_display()
        self.total = len(books)
        self.selected_ids.intersection_update(b['id'] for b in books)
        smart = {entry['name']: entry['rules'] for entry in self.db.get_smart_collections()}
        self.update_undo()
        self.update_filters(books)
        status_counts = Counter(b.get('reading_status', 'unread') for b in books)
        for k, l in self.metrics.items():
            count = len(books) if k == 'all' else status_counts[k]
            caption = self.metric_captions[k]
            if k == 'all' and get_language() == 'EN' and count == 1:
                caption = 'book'
            l.setText(format_book_count(count) if k == 'all' else f'{format_ui_integer(count)} {caption}')
            l.setAccessibleName(l.text())
            l.setChecked(self.scope == (k, ''))
            l.ensurePolished()
            l.setFixedWidth(max(
                l.sizeHint().width(),
                l.fontMetrics().horizontalAdvance(l.text()) + l.iconSize().width() + 20
            ))
        key, name = self.scope
        self.heading.setText(name if key in ('list', 'smart', 'series') else {'all': tx('Kütüphanem', 'My library'), 'favorites': tx('Favoriler', 'Favorites'), 'loans': tx('Ödünç durumu', 'Loan status'), 'wishlist': text('wishlist'), 'read': text('read'), 'unread': text('unread'), 'in_progress': text('in_progress')}[key])
        self.list_delete.setVisible(key in ('list', 'smart'))
        self.smart_edit.setVisible(key in ('list', 'smart', 'series'))
        self.smart_edit.setText(tx('Kurallar', 'Rules') if key == 'smart' else tx('Düzenle', 'Edit'))
        self.organization_back.setVisible(key in ('list', 'smart', 'series'))
        self.organization_back.setText(tx('‹ Seriler', '‹ Series') if key == 'series' else tx('‹ Koleksiyonlar', '‹ Collections'))
        self.series_summary.setVisible(key == 'series')
        if key == 'series':
            group = next((g for g in series_groups(books, self.db.get_series_lengths()) if g['key'] == canonical(name)), None)
            self.series_summary.setText(series_summary(group) if group else tx('Bu seride kayıtlı kitap yok.', 'No recorded books in this series.'))
        self.update_navigation()
        if self.content_pages.currentWidget() is self.insights_page:
            self.insights_page.refresh()
        elif self.content_pages.currentWidget() is self.collections_page:
            self.collections_page.refresh(books)
        elif self.content_pages.currentWidget() is self.series_page:
            self.series_page.refresh(books)
        elif self.content_pages.currentWidget() is self.home_page:
            self.home_page.refresh()
        self.results = filter_books(
            books, scope=self.scope, query=self.query,
            filters=self.filters, sort_by=self.sort, smart_rules=smart.get(name) if key == 'smart' else None,
        )
        self.render(reuse_cards=reuse_cards or self.content_pages.currentWidget() is not self.library_page)

    def favorite_action_text(self, book):
        return tx('Favoriden çıkar', 'Remove from favorites') if is_favorite(book) else tx('Favoriye ekle', 'Add to favorites')

    def render(self, reuse_cards=False):
        self.shelf_btn.setChecked(self.view == 'shelf')
        self.grid_btn.setChecked(self.view == 'grid')
        self.table_btn.setChecked(self.view == 'table')
        shelf_mode = self.view == 'shelf' and not self.selecting
        ordered = self.shelf_view.ordered_books(self.results) if self.view == 'shelf' else self.results
        n = len(ordered)
        self.shelf_view.toolbar.setVisible(shelf_mode and bool(self.results))
        page_size = SHELF_PAGE_SIZE if self.view == 'shelf' else PAGE_SIZE
        self.page = max(0, min(self.page, max(0, (n-1)//page_size)))
        start = self.page*page_size
        self.display_order = ordered
        self.shown = ordered[start: start+page_size]
        self.update_selection_panel()
        self.count.setText(format_book_count(len(self.results)))
        page_caption = txf('{0}–{1} / {2} kitap', '{0}–{1} / {2} books', start + 1, start + len(self.shown), n) if n else '0'
        multiple_pages = n > page_size
        self.page_info.setText(page_caption)
        self.prev.setEnabled(self.page > 0)
        self.next.setEnabled(start + page_size < n)
        for control in (self.page_info, self.prev, self.next):
            control.setVisible(multiple_pages)
        if not n:
            self.shelf_view.render([])
            self.park_cards()
            self.stack.setCurrentIndex(2)
            self.empty_title.setText(tx('İlk kitabını ekle', 'Add your first book') if not self.total else tx('Burada henüz kitap yok', 'No books here yet'))
            self.empty_text.setText(tx('Kütüphaneni kendi kitaplarınla oluştur.', 'Build your library with your own books.') if not self.total else (tx(
                'Kitapların menüsünden bu koleksiyona kitap ekleyebilirsin.',
                'Add books to this collection from their action menus.'
            ) if self.scope[0] == 'list' and not self.query and not any(self.filters.values()) else tx('Aramayı, filtreleri veya koleksiyon kurallarını kontrol et.', 'Check your search, filters or collection rules.')))
            self.empty_btn.setText(text('add_book') if not self.total else tx('Tüm kitaplara dön', 'Back to all books'))
            return
        if self.view == 'shelf' and not self.selecting:
            self.park_cards()
            offset=self.shelf_view.verticalScrollBar().value()
            self.stack.setCurrentWidget(self.shelf_view)
            self.shelf_view.render(self.shown)
            self.shelf_view.verticalScrollBar().setValue(offset if reuse_cards else 0)
            return
        if self.view == 'grid' or self.view == 'shelf':
            self.stack.setCurrentIndex(0)
            offset = self.scroll.verticalScrollBar().value()
            self.render_grid_cards()
            self.resize_timer.start()
            self.scroll.verticalScrollBar().setValue(offset if reuse_cards else 0)
        else:
            self.park_cards()
            offset = self.table.verticalScrollBar().value()
            selected = self.table.currentRow()
            self.stack.setCurrentIndex(1)
            self._rendering_table = True
            self.table.setRowCount(len(self.shown))
            loan_view = self.scope[0] == 'loans'
            headers = [tx('Kitap', 'Book'), tx('Yazar', 'Author'), tx('Kişi', 'Person'), tx('Ödünç tarihi', 'Loan date'), tx('İade tarihi', 'Due date'), tx('Sahiplik', 'Ownership')] if loan_view else [tx('Kitap', 'Book'), tx('Yazar', 'Author'), tx('Kategori', 'Category'), tx('Durum', 'Status'), tx('Dil', 'Language'), tx('Sahiplik', 'Ownership')]
            self.table.setHorizontalHeaderLabels(headers)
            self.table.configure_columns(loan_view)
            for r, b in enumerate(self.shown):
                if loan_view:
                    loan = loan_of(b)
                    due = date_caption(loan['due_date'])
                    if overdue(b):
                        due += ' · ' + tx('Gecikti', 'Overdue')
                    vals = [b.get('title', ''), b.get('author', ''), loan['person'], date_caption(loan['date']), due, ownership_caption(ownership_of(b))]
                else:
                    vals = [b.get('title', ''), b.get('author', ''), b.get('category', ''), text(b.get('reading_status', 'unread')), b.get('language', ''), ownership_caption(ownership_of(b))]
                if self.scope[0] == 'series' and series_number(b):
                    vals[0] = f'#{series_number(b)} · {vals[0]}'
                for c, v in enumerate(vals):
                    item = QTableWidgetItem(str(v or '—'))
                    item.setToolTip(safe_tooltip(str(v or '—')))
                    if not loan_view and c == 3:
                        page, total, percent = progress_of(b)
                        detail = f'{page}/{total} · {percent}%' if total else (f'{percent}%' if b.get('reading_status') == 'read' else f'{page} {tx("sayfa", "pages")}' if page else '')
                        if detail:
                            item.setToolTip(safe_tooltip(f'{v} · {detail}'))
                    if c == 0:
                        if self.selecting:
                            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                            item.setCheckState(Qt.Checked if b['id'] in self.selected_ids else Qt.Unchecked)
                        item.setIcon(QIcon(cover_pixmap(b, QSize(28, 40), self.theme)))
                    self.table.setItem(r, c, item)
            self._rendering_table = False
            if reuse_cards:
                if 0 <= selected < len(self.shown):
                    self.table.selectRow(selected)
                self.table.verticalScrollBar().setValue(offset)

    def render_grid_cards(self):
        # A bounded set of reusable slots; the active list remains the page order.
        context = (self.theme, get_language(), self.card_mode, self.animations,
                   self.selecting, self.scope[0] == 'series')
        if self._card_context != context:
            self.clear_cards()
            self._card_context = context
        reserved_rows = card_rows(self.shown)
        _, width = self.grid_geometry()
        was_enabled = self.grid_body.updatesEnabled()
        if was_enabled:
            self.grid_body.setUpdatesEnabled(False)
        try:
            old_count = len(self.cards)
            count = len(self.shown)
            for card in self.cards[count:]:
                self.grid.removeWidget(card)
                card.park()
            for i, book in enumerate(self.shown):
                selected = book['id'] in self.selected_ids
                if i < len(self._card_pool):
                    card = self._card_pool[i]
                    card.bind_book(book, reserved_rows, selected)
                else:
                    card = BookCard(book, self.theme, self.open_book, self.book_menu,
                                    parent=self.grid_body,
                                    selection_callback=self.set_selected if self.selecting else None,
                                    selected=selected, mode=self.card_mode,
                                    animations=self.animations,
                                    series_context=self.scope[0] == 'series',
                                    reserved_rows=reserved_rows, initial_width=width)
                    card._drag_filter = CardDrag(card, self)
                    self._card_pool.append(card)
            self.cards = self._card_pool[:count]
            if old_count != count:
                self.columns = 0
            self.reflow()
            for card in self.cards[old_count:]:
                card.show()
        finally:
            if was_enabled:
                self.grid_body.setUpdatesEnabled(True)

    def park_cards(self):
        """Detach inactive slots; keep at most one page for return/search reuse."""
        for card in self.cards:
            self.grid.removeWidget(card)
            card.park()
        self.cards = []
        self.columns = 0
        self.card_width = 0
        self.grid_body.setMinimumHeight(0)

    def clear_cards(self):
        self.park_cards()
        for card in self._card_pool:
            card.deleteLater()
        self._card_pool = []
        self._card_context = None

    def reflow_filters(self):
        if self._building or not hasattr(self, 'filter_layout'):
            return
        cols = 3 if self.width() < 1120 else 6
        if self._filter_columns == cols:
            return
        self._filter_columns = cols
        for i, cell in enumerate(self.filter_cells):
            self.filter_layout.removeWidget(cell)
            self.filter_layout.addWidget(cell, i // cols, i % cols)
        self.filter_layout.removeWidget(self.filter_clear)
        index = len(self.filter_cells)
        self.filter_layout.addWidget(self.filter_clear, index // cols, index % cols, Qt.AlignBottom)
        self.filter_layout.removeWidget(self.save_filter_collection)
        self.filter_layout.addWidget(self.save_filter_collection, index // cols + 1, 0, 1, cols)

    def reflow(self):
        if self._closing or self._building:
            return
        self.reflow_filters()
        if not hasattr(self, 'grid') or not self.cards or (self.view != 'grid' and not (self.view == 'shelf' and self.selecting)):
            return
        cols, width = self.grid_geometry()
        # Width changes do not require removing/reinserting widgets if their
        # grid positions remain the same. Optional rows can change at any width.
        reposition = cols != self.columns
        if width != self.card_width or reposition:
            self.columns = cols
            self.card_width = width
            for w in self.cards:
                w.set_card_width(width)
        if reposition:
            for w in self.cards:
                self.grid.removeWidget(w)
            for i, w in enumerate(self.cards):
                self.grid.addWidget(w, i // cols, i % cols)
        rows = (len(self.cards)+cols-1) // cols
        height = sum(max(w.height() for w in self.cards[i:i+cols])
                     for i in range(0, len(self.cards), cols)) + max(0, rows-1)*GRID_GAP
        if self.grid_body.minimumHeight() != height:
            self.grid_body.setMinimumHeight(height)

    def grid_geometry(self):
        available = self.scroll.viewport().width()
        target = CARD_SIZES[self.card_size]
        cols = max(1, (available+GRID_GAP) // (target+16+GRID_GAP))
        width = max(target-20, min(target+25, (available-GRID_GAP*(cols-1)) // cols-16))
        return cols, width

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'resize_timer') and not self._closing:
            self.resize_timer.start()

    def change_page(self, delta):
        self.page += delta
        self.refresh()
        # The fixed header remains accessible at any scroll position.
        # Explicit page navigation starts at the top in every library view.
        active = self.stack.currentWidget()
        if active in (self.scroll, self.table, self.shelf_view):
            active.verticalScrollBar().setValue(0)

    def empty_action(self):
        if not self.total:
            self.add_book()
        else:
            self.scope = ('all', '')
            self.clear_filters()

    def operation(self, fn):
        try:
            return fn()
        except Exception as e:
            localized_notice(self, text('error'), str(e))
            return False

    def add_book(self):
        if self.content_pages.currentWidget() is not self.library_page:
            self.select_scope('all')
        while True:
            dlg = BookDialog(self, initial_series=self.scope[1] if self.scope[0] == 'series' else '')
            if not dlg.exec() or not dlg.add_another:
                break

    def edit_book(self, book):
        BookDialog(self, book).exec()

    def save_book(self, data, book_id=None):
        def save():
            if book_id:
                return self.db.update_book(book_id, data)
            return self.db.add_book(
                title=data['title'],
                author=data['author'],
                isbn=data['isbn'],
                year=data['year'],
                publisher=data['publisher'],
                category=data['category'],
                subcategory=data['subcategory'],
                language=data['language'],
                owned=data['owned'],
                reading_status=data['reading_status'],
                cover_path=data['cover'],
                ownership=data.get('ownership', ownership_of(data)),
                **{key: data[key] for key in ('series', 'series_number', 'tags', 'rating', 'loan', 'reading_update', 'translator', 'edition') if key in data},
                collection=self.scope[1] if self.scope[0] == 'list' else None
            )
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = self.operation(save)
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self.refresh()
            self.statusBar().showMessage(tx('Kitap kaydedildi.', 'Book saved.'), 3000)
        return bool(ok)

    def favorite(self, book):
        lists = book.get('lists', [])
        current = is_favorite(book)
        if self.operation(lambda: self.db.update_book(
            book['id'],
            {'is_favorite': not current, 'lists': [x for x in lists if x != 'Favorilerim']}
        )):
            bar = self.scroll.verticalScrollBar()
            offset = bar.value()
            self.refresh()
            bar.setValue(offset)

    def open_selected(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.shown) and not self.selecting:
            self.open_book(self.shown[r])

    def table_menu(self, pos):
        row = self.table.rowAt(pos.y())
        if row < 0 or self.selecting:
            return
        self.book_menu(self.shown[row], self.table.viewport().mapToGlobal(pos))

    def book_menu(self, b, anchor):
        m = QMenu(self)
        m.addAction(tx('Detaylar', 'Details'), lambda: self.open_book(b))
        m.addAction(tx('Okuma ilerlemesi', 'Reading progress'), lambda: self.open_reading(b))
        if b.get('reading_status') == 'in_progress':
            m.addAction(tx('Hızlı sayfa güncelle', 'Quick page update'), lambda: self.quick_progress(b))
        m.addAction(text('edit_book'), lambda: BookDialog(self, b).exec())
        m.addAction(tx('Benzer kitap ekle', 'Add similar book'), lambda: BookDialog(self, template=b).exec())
        m.addAction(tx('Benzer kitaplar', 'Similar books'), lambda: self.open_intelligence(b))
        m.addAction(self.favorite_action_text(b), lambda: self.favorite(b))
        m.addAction(text('manage_lists'), lambda: self.manage_lists(b))
        if b.get('reading_status') != 'read':
            queued = any(x['id']==b['id'] for x in queue_books([b]))
            m.addAction(tx('Okuma kuyruğundan çıkar','Remove from queue') if queued else tx('Okuma kuyruğuna ekle','Add to reading queue'),lambda:self.toggle_queue(b))
        m.addAction(tx('Sahiplik ve ödünç', 'Ownership and loans'), lambda: self.manage_loan(b))
        m.addSeparator()
        m.addAction(tx('Sil', 'Delete'), lambda: self.delete_book(b))
        exec_action_menu(m, anchor)

    def manage_loan(self, book):
        dialog = LoanDialog(self, book)
        if dialog.exec() == QDialog.DialogCode.Accepted and self.operation(lambda: self.db.update_book(book['id'], dialog.result_data)):
            self.refresh()
            self.statusBar().showMessage(tx('Sahiplik güncellendi.', 'Ownership updated.'), 3000)

    def open_journal(self):
        from refined_ui import JournalDialog
        JournalDialog(self).exec()

    def open_book(self, book, reading=False):
        # Use the current filtered/sorted result order, across page boundaries.
        # Iterative navigation avoids nested modal dialogs for previous/next.
        order = getattr(self,'display_order',self.results)
        self.detail_context = order if any(b['id']==book['id'] for b in order) else self.db.get_books_for_display()
        try:
            while book is not None:
                if self.remember_recent:
                    self.recent_ids = ([book['id']] + [i for i in self.recent_ids if i != book['id']])[:20]
                    self.settings.setValue('recent_ids',self.recent_ids)
                dlg = BookDetails(self, book)
                if reading:
                    dlg.tabs.setCurrentIndex(dlg.reading_tab_index)
                dlg.exec()
                book = dlg.next_book
                dlg.deleteLater()
        finally:
            self.detail_context = None
        if self.content_pages.currentWidget() is self.home_page:
            self.home_page.refresh()

    def quick_progress(self, book):
        from reading_features import progress_of, MAX_PAGES
        page, total, _ = progress_of(book)
        dialog = QDialog(self)
        dialog.setWindowTitle(tx('Hızlı ilerleme', 'Quick progress'))
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(str(book.get('title', '')), 'section', True))
        field = QSpinBox(dialog)
        field.setRange(0, total or MAX_PAGES)
        field.setValue(page)
        layout.addWidget(field)
        row = QHBoxLayout()
        for n in (10, 20):
            row.addWidget(button(f'+{n}', lambda checked=False, delta=n: field.setValue(min(field.maximum(), field.value() + delta))))
        layout.addLayout(row)
        layout.addLayout(dialog_footer(text('cancel'), dialog.reject, text('save'), dialog.accept))
        if dialog.exec() and field.value() != page and self.operation(lambda: self.db.update_book(book['id'], {'reading_update': {'page': field.value()}})):
            self.refresh(reuse_cards=True)

    def open_reading(self, book):
        self.open_book(book, reading=True)

    def toggle_selection(self, checked=False):
        self.selecting = bool(checked)
        self.selected_ids.clear()
        self.render()

    def update_selection_panel(self):
        self.bulk_panel.setVisible(self.selecting)
        count = len(self.selected_ids)
        self.selection_label.setText(txf('{0} kitap seçildi', '{0} selected', count))
        self.bulk_edit_btn.setEnabled(bool(count))
        self.bulk_delete_btn.setEnabled(bool(count))
        self.select_page_btn.setEnabled(bool(self.shown))
        all_selected = bool(self.shown) and all(b['id'] in self.selected_ids for b in self.shown)
        self.select_page_btn.setText(tx('Sayfa seçimini kaldır', 'Deselect page') if all_selected else tx('Bu sayfayı seç', 'Select page'))
        result_ids = {book['id'] for book in self.display_order}
        self.select_all_btn.setEnabled(bool(result_ids))
        self.select_all_btn.setText(tx('Tüm seçimleri kaldır', 'Deselect all')
                                    if result_ids and result_ids <= self.selected_ids
                                    else tx('Tümünü seç', 'Select all'))

    def set_selected(self, book_id, checked):
        if checked:
            self.selected_ids.add(book_id)
        else:
            self.selected_ids.discard(book_id)
        self.update_selection_panel()

    def table_selection_changed(self, item):
        if self.selecting and not self._rendering_table and item.column() == 0 and 0 <= item.row() < len(self.shown):
            self.set_selected(self.shown[item.row()]['id'], item.checkState() == Qt.Checked)

    def select_page(self):
        ids = {book['id'] for book in self.shown}
        if ids <= self.selected_ids:
            self.selected_ids.difference_update(ids)
        else:
            self.selected_ids.update(ids)
        self.render()

    def select_all(self):
        if not self.selecting:
            return
        # Apply a pending search before selecting, never use stale results.
        if self.search_timer.isActive():
            self.search_timer.stop()
            self.refresh()
        ids = {book['id'] for book in self.display_order}
        if not ids:
            return
        if ids <= self.selected_ids:
            self.selected_ids.clear()
        else:
            # All pages in the current result set (or current shelf group).
            # Replace the selection so hidden books cannot be added accidentally.
            self.selected_ids = ids
        self.render()

    def finish_selection(self):
        self.selecting = False
        self.select_btn.setChecked(False)
        self.selected_ids.clear()
        self.refresh()

    def bulk_edit(self):
        if not self.selected_ids:
            return
        dlg = BulkDialog(self, len(self.selected_ids))
        if dlg.exec() and any(v is not None for v in dlg.changes().values()):
            changes = dlg.changes()
            if changes.get('status') == 'unread' and any(resets_progress(b, 'unread') for b in self.db.get_all_books() if b['id'] in self.selected_ids):
                if not confirm_delete(self, tx('İlerlemeyi sıfırla', 'Reset progress'),
                    tx('Seçili kitapların mevcut ilerlemesi sıfırlanacak. Önceki okuma kayıtları korunacak.', 'Current progress of selected books will reset. Previous reading records will be preserved.'), tx('Sıfırla', 'Reset')):
                    return
            if self.operation(lambda: self.db.bulk_update(self.selected_ids, **changes)):
                self.finish_selection()

    def bulk_delete(self):
        count = len(self.selected_ids)
        if count and confirm_delete(self, text('delete_confirm'), txf('{0} kitap silinsin mi? Geri alabilirsin.', 'Delete {0} books? You can undo this.', count), tx('Sil', 'Delete')):
            if self.operation(lambda: self.db.delete_books(self.selected_ids)):
                self.settings.remove('dismissed_deletion')
                self.finish_selection()

    def update_undo(self):
        count, token = self.db.last_deletion()
        dismissed = bool(count) and self.settings.value('dismissed_deletion', '') == token
        self.undo_label.setText(txf('Son silme: {0} kitap', 'Last deletion: {0} book(s)', count))
        self.undo_panel.setVisible(bool(count) and not dismissed)
        self.undo_reopen.setVisible(dismissed)

    def dismiss_undo(self):
        count, token = self.db.last_deletion()
        if count:
            self.settings.setValue('dismissed_deletion', token)
            self.settings.sync()
        self.update_undo()

    def show_undo(self):
        self.settings.remove('dismissed_deletion')
        self.settings.sync()
        self.update_undo()

    def undo_delete(self):
        if self.operation(self.db.undo_delete):
            self.settings.remove('dismissed_deletion')
            self.rebuild_lists()
            self.refresh()
            self.statusBar().showMessage(tx('Kitaplar geri yüklendi.', 'Books restored.'), 3000)

    def save_filters_as_collection(self):
        mapping = {'stock': 'ownership', 'status': 'reading_status'}
        rules = {mapping.get(k, k): int(v) if k == 'rating' else v for k, v in self.filters.items() if v}
        if not rules:
            localized_notice(self, text('warning'), tx('Önce bir filtre seç.', 'Choose a filter first.'))
            return
        self.smart_collection_dialog({'rules': rules})

    def create_smart_collection(self):
        self.smart_collection_dialog()

    def edit_collection(self):
        if self.scope[0] == 'series':
            self.series_menu(self.scope[1], self.smart_edit)
            return
        if self.scope[0] == 'smart':
            self.edit_smart_collection()
            return
        if self.scope[0] != 'list':
            return
        name = self.scope[1]
        menu = QMenu(self)
        menu.addAction(tx('Mevcut kitap ekle', 'Add existing books'), lambda: self.pick_collection_books(name))
        menu.addAction(tx('Yeniden adlandır', 'Rename'), lambda: self.rename_collection(name))
        names = self.db.get_custom_lists()
        up = menu.addAction(tx('Yukarı taşı', 'Move up'), lambda: self.move_collection(name, -1))
        down = menu.addAction(tx('Aşağı taşı', 'Move down'), lambda: self.move_collection(name, 1))
        up.setEnabled(names.index(name) > 0)
        down.setEnabled(names.index(name) < len(names)-1)
        exec_action_menu(menu, self.smart_edit)

    def rename_collection(self, name):
        new, ok = QInputDialog.getText(self, tx('Koleksiyonu düzenle', 'Edit collection'), tx('Koleksiyon adı', 'Collection name'), text=name)
        if ok and self.operation(lambda: self.db.rename_collection(name, new)):
            if self.scope == ('list', name):
                self.scope = ('list', new.strip())
            self.rebuild_lists()
            self.refresh()

    def move_collection(self, name, delta):
        if self.operation(lambda: self.db.move_collection(name, delta)):
            self.rebuild_lists()
            self.refresh()

    def edit_smart_collection(self):
        entry = next((x for x in self.db.get_smart_collections() if x['name'] == self.scope[1]), None)
        if entry:
            self.smart_collection_dialog(entry)

    def smart_collection_dialog(self, entry=None):
        dlg = SmartCollectionDialog(self, entry)
        if dlg.exec():
            name, rules = dlg.result_data
            if self.operation(lambda: self.db.save_smart_collection(name, rules, entry.get('name') if entry else None)):
                self.rebuild_lists()
                self.select_scope('smart', name)

    def author_from_book(self, book):
        self.select_metric('all')
        self.filters['author'] = book.get('author','')
        self.refresh()

    def filter_from_book(self, book, key):
        self.select_metric('all')
        self.filters['category'] = book.get('category', '')
        if key == 'subcategory':
            self.filters['subcategory'] = book.get('subcategory', '')
        self.refresh()

    def create_list(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(text('new_list_title'))
        dlg.resize(400, 180)
        l = QVBoxLayout(dlg)
        l.setContentsMargins(24, 22, 24, 20)
        l.setSpacing(12)
        l.addWidget(label(tx('Yeni koleksiyon', 'New collection'), 'dialogTitle'))
        field = QLineEdit()
        field.setPlaceholderText(tx('Örn. Tarih kitapları', 'e.g. History books'))
        field.setAccessibleName(text('list_name'))
        l.addWidget(field)
        l.addWidget(divider())
        l.addLayout(dialog_footer(text('cancel'), dlg.reject, text('save'), dlg.accept))
        field.setFocus()
        if not dlg.exec():
            return
        name = field.text().strip()
        if not name:
            return
        reserved = {'all', 'all_list', 'favorites', 'favorilerim', 'favoriler', 'tümü', 'tüm kitaplar', 'all books', '⭐ favorites', '⭐ favorilerim'}
        if normalize(name) in reserved or any(normalize(x) == normalize(name) for x in self.db.get_custom_lists()):
            localized_notice(
                self,
                text('warning'),
                tx('Bu liste adı kullanılıyor.', 'This list name is already in use.')
            )
            return
        if self.operation(lambda: (self.db.add_custom_list(name), True)[1]):
            self.rebuild_lists()
            self.select_scope('list', name)

    def delete_list(self):
        if self.scope[0] in ('list', 'smart'):
            self.delete_collection(*self.scope)

    def delete_collection(self, kind, name):
        if kind not in ('list', 'smart'):
            return
        if not confirm_delete(self, tx('Koleksiyonu sil', 'Delete collection'),
                txf('“{0}” koleksiyonu silinsin mi? Kitapların silinmeyecek.', 'Delete “{0}”? Your books will not be deleted.', name),
                tx('Koleksiyonu sil', 'Delete collection')):
            return
        if self.operation(lambda: self.db.delete_smart_collection(name) if kind == 'smart' else (self.db.delete_custom_list(name), True)[1]):
            if self.scope == (kind, name):
                self.scope = ('all', '')
            self.open_collections()
            self.refresh()

    def series_menu(self, name, anchor):
        menu = QMenu(self)
        menu.addAction(tx('Seriyi aç', 'Open series'), lambda: self.select_scope('series', name))
        def add():
            self.select_scope('series', name)
            self.add_book()
        menu.addAction(tx('Seriye kitap ekle', 'Add book to series'), add)
        menu.addAction(tx('Seri uzunluğu', 'Series length'), lambda: self.edit_series_length(name))
        menu.addAction(tx('Yeniden adlandır', 'Rename'), lambda: self.rename_series(name))
        menu.addAction(tx('Başka seriyle birleştir', 'Merge with another series'), lambda: self.merge_series(name))
        exec_action_menu(menu, anchor)

    def edit_series_length(self, name):
        current = self.db.get_series_lengths().get(canonical(name), 0)
        value, ok = QInputDialog.getInt(self, tx('Seri uzunluğu', 'Series length'),
            tx('Toplam kitap sayısı (0 = bilinmiyor)', 'Total number of books (0 = unknown)'), current, 0, 10000)
        if ok and self.operation(lambda: self.db.set_series_length(name, value)):
            self.refresh()

    def rename_series(self, name):
        new, ok = QInputDialog.getText(self, tx('Seriyi yeniden adlandır', 'Rename series'), tx('Seri adı', 'Series name'), text=name)
        if ok and new.strip() and self.operation(lambda: self.db.rename_series(name, new)):
            if self.scope[0] == 'series' and canonical(self.scope[1]) == canonical(name):
                self.scope = ('series', new.strip())
            self.refresh()

    def merge_series(self, name):
        choices = [g['name'] for g in series_groups(self.db.get_all_books()) if g['key'] != canonical(name)]
        if not choices:
            localized_notice(self, text('warning'), tx('Birleştirilecek başka seri yok.', 'No other series to merge.'))
            return
        target, ok = QInputDialog.getItem(self, tx('Serileri birleştir', 'Merge series'), tx('Hedef seri', 'Target series'), choices, 0, False)
        if not ok or not confirm_delete(self, tx('Serileri birleştir', 'Merge series'),
                txf('“{0}” serisi “{1}” ile birleşsin mi? Kitaplar ve sıra numaraları korunur. İki toplamdan büyük olan kullanılır.', 'Merge “{0}” into “{1}”? Books and numbers are preserved. The larger declared total is retained.', name, target), tx('Birleştir', 'Merge')):
            return
        if self.operation(lambda: self.db.rename_series(name, target, merge=True)):
            if self.scope[0] == 'series' and canonical(self.scope[1]) == canonical(name):
                self.scope = ('series', target)
            self.refresh()

    def manage_lists(self, book):
        dlg = QDialog(self)
        dlg.setWindowTitle(text('manage_lists'))
        dlg.resize(440, 390)
        l = QVBoxLayout(dlg)
        l.setContentsMargins(24, 22, 24, 20)
        l.setSpacing(12)
        l.addWidget(label(tx('Koleksiyonları yönet', 'Manage collections'), 'dialogTitle'))
        l.addWidget(label(book.get('title', ''), 'section', True))
        l.addWidget(label(
            tx('Kitabın yer alacağı koleksiyonları seç.', 'Choose the collections for this book.'),
            'muted',
            True
        ))
        l.addWidget(divider())
        scroll = QScrollArea()
        panel = QWidget()
        themed_scroll(scroll, panel)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 4, 0)
        pl.setSpacing(7)
        checks = {}
        fav = QCheckBox(tx('Favoriler', 'Favorites'))
        fav.setObjectName('collectionCheck')
        fav.setChecked(is_favorite(book))
        pl.addWidget(fav)
        for name in self.db.get_custom_lists():
            w = QCheckBox(name)
            w.setObjectName('collectionCheck')
            w.setToolTip(safe_tooltip(name))
            w.setChecked(name in book.get('lists', []))
            checks[name] = w
            pl.addWidget(w)
        if not self.db.get_custom_lists():
            pl.addWidget(label(
                tx('Henüz koleksiyon yok. Sol menüden yeni koleksiyon oluşturabilirsin.', 'No collections yet. You can create one from the sidebar.'),
                'muted',
                True
            ))
        pl.addStretch()
        l.addWidget(scroll, 1)
        l.addWidget(divider())
        l.addLayout(dialog_footer(text('cancel'), dlg.reject, text('save'), dlg.accept))
        if dlg.exec():
            if self.operation(lambda: self.db.update_book(
                book['id'],
                {'is_favorite': fav.isChecked(), 'lists': [k for k, w in checks.items() if w.isChecked()]}
            )):
                self.refresh()

    def delete_book(self, book, dlg=None):
        if confirm_delete(
            dlg or self,
            text('delete_confirm'),
            text('book_delete_msg').format(title=book['title']),
            tx('Kitabı sil', 'Delete book')
        ):
            if self.operation(lambda: self.db.delete_book(book['id'])):
                self.settings.remove('dismissed_deletion')
                if dlg is not None:
                    dlg.accept()
                self.refresh()


def set_windows_app_id():
    """Give the desktop application an identity independent of Python."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        set_app_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        set_app_id.argtypes = [wintypes.LPCWSTR]
        set_app_id.restype = ctypes.c_long
        set_app_id("Shelfy.DigitalLibrary")


def application_icon():
    for filename in ("favicon.ico", "icon.png"):
        icon = QIcon(str(ROOT / "assets" / filename))
        if not icon.isNull() and not icon.pixmap(32, 32).isNull():
            return icon
    return QIcon()


def run():
    set_windows_app_id()
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setApplicationName('Shelfy')
    app.setOrganizationName('Shelfy')
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(True)
    app.setWindowIcon(application_icon())
    root = Path(get_base_path()) / 'data'
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root / 'library.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        localized_notice(None, 'Shelfy', 'Shelfy is already open or the library is locked. / Shelfy zaten açık veya kütüphane kilitli.')
        return 1
    db = JSONManager()
    try:
        db.validate_storage()
    except (ValueError, OSError) as error:
        if not confirm_delete(None, 'Shelfy', 'Kütüphane okunamadı. Yedek dosyası seçmek ister misin? / Library could not be read. Select a backup?\n' + str(error), 'Geri yükle / Restore'):
            return 1
        path, _ = QFileDialog.getOpenFileName(None, 'Shelfy backup', str(root), 'Shelfy backups (*.zip *.bak *.json)')
        if not path:
            return 1
        try:
            if path.lower().endswith('.zip'):
                restore_backup(db, path)
            else:
                restore_json_backup(db, path)
        except Exception as restore_error:
            localized_notice(None, 'Shelfy', str(restore_error))
            return 1
    window = App(db=db)
    window.show()
    window.schedule_backup()
    # Recover normal windows after monitor removal or scaling changes, even
    # when a small part of the old geometry still intersects a screen.
    fit_normal_window(window)
    try:
        return app.exec()
    finally:
        lock.unlock()

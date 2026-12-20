"""Build the library sidebar, header, filters and result views."""
from tooltip_security import safe_tooltip
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QShortcut, QKeySequence
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QScrollArea, QLabel, QTableWidget, QHeaderView, QAbstractItemView,
    QStackedWidget, QSizePolicy, QLayout, QComboBox)
from theme import ROOT
from modern_ui import tx, text, label, button, combo, set_combo, ui_icon, with_icon, divider, ElidedLabel
from book_card import GRID_GAP
from refinement_widgets import LibraryTable, CollectionDropButton
from translations import get_language
from collection_management_ui import SORT_KEYS, filter_fields


def loan_tabs():
    return (
        ('', tx('Tümü', 'All')),
        ('borrowed_in', tx('Ödünç aldım', 'Borrowed')),
        ('loaned_out', tx('Ödünç verdim', 'Loaned')),
        ('overdue', tx('Gecikenler', 'Overdue')),
    )


def build_sidebar(self):
    side = QFrame()
    side.setObjectName('sidebar')
    side.setMinimumWidth(0)
    sl = QVBoxLayout(side)
    sl.setContentsMargins(16, 16, 16, 14)
    sl.setSpacing(5)
    # Brand artwork: transparent PNG, shared by both themes.
    logo = QLabel()
    logo.setObjectName('brandLogo')
    logo.setAccessibleName('Shelfy')
    logo.setAlignment(Qt.AlignCenter)
    logo.setFixedHeight(64)
    brand = QPixmap(str(ROOT/'assets'/'logo.png'))
    if not brand.isNull():
        ratio = max(1.0, self.devicePixelRatioF())
        brand = brand.scaled(QSize(round(162*ratio), round(54*ratio)), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        brand.setDevicePixelRatio(ratio)
        logo.setPixmap(brand)
    else:
        logo.setText('Shelfy')
    sl.addWidget(logo)
    sl.addSpacing(6)
    self.library_label = label(tx('KÜTÜPHANE', 'LIBRARY'), 'eyebrow')
    sl.addWidget(self.library_label)
    self.home_btn = with_icon(button(tx('Okuma alanım', 'My reading space'), self.open_home, 'nav'), 'home', self.theme)
    self.home_btn.setCheckable(True)
    self.home_btn.setFixedHeight(34)
    sl.addWidget(self.home_btn)
    self.nav = {}
    for key, caption in [('all', tx('Tüm kitaplar', 'All books')), ('in_progress', text('in_progress')), ('unread', text('unread')), ('read', text('read')), ('favorites', tx('Favoriler', 'Favorites')), ('wishlist', text('wishlist')), ('loans', tx('Ödünç durumu', 'Loan status'))]:
        b = with_icon(button(caption, lambda checked=False, k=key: self.select_scope(k), 'nav'), 'borrowed' if key == 'loans' else key, self.theme)
        b.setCheckable(True)
        b.setFixedHeight(34)
        sl.addWidget(b)
        self.nav[(key, '')] = b
    sl.addSpacing(5)
    sl.addWidget(divider())
    self.collections_btn = with_icon(CollectionDropButton(self, None), 'collection', self.theme)
    self.collections_btn.setText(tx('Koleksiyonlar', 'Collections'))
    self.collections_btn.setCheckable(True)
    self.collections_btn.setFixedHeight(34)
    sl.addWidget(self.collections_btn)
    self.series_btn = with_icon(button(tx('Seriler', 'Series'), self.open_series, 'nav'), 'series', self.theme)
    self.series_btn.setCheckable(True)
    self.series_btn.setFixedHeight(34)
    sl.addWidget(self.series_btn)
    self.insights_btn = with_icon(button(tx('Okuma istatistikleri', 'Reading insights'), self.open_insights, 'nav'), 'insights', self.theme)
    self.insights_btn.setCheckable(True)
    self.insights_btn.setFixedHeight(34)
    sl.addWidget(self.insights_btn)
    self.settings_btn = with_icon(button(tx('Ayarlar', 'Settings'), self.open_settings, 'nav'), 'settings', self.theme)
    self.settings_btn.setCheckable(True)
    self.settings_btn.setFixedHeight(34)
    sl.addWidget(self.settings_btn)
    sl.addStretch(1)
    sl.addWidget(divider())
    prefs = QHBoxLayout()
    prefs.setSpacing(6)
    theme_name = tx('Açık tema', 'Light theme') if self.theme == 'Dark' else tx('Koyu tema', 'Dark theme')
    theme_btn = with_icon(
        button('', self.toggle_theme, 'prefButton', theme_name),
        'sun' if self.theme == 'Dark' else 'moon',
        self.theme,
        size=17
    )
    theme_btn.setFixedSize(78, 34)
    prefs.addWidget(theme_btn)
    self.theme_btn = theme_btn
    theme_btn.setToolTip('')
    lang_btn = with_icon(
        button(get_language(), self.show_language_menu, 'prefButton', tx('Dil seçimi', 'Language selector')),
        'language',
        self.theme,
        size=17
    )
    lang_btn.setFixedSize(78, 34)
    prefs.addWidget(lang_btn)
    self.lang_btn = lang_btn
    lang_btn.setToolTip('')
    prefs.addStretch()
    sl.addLayout(prefs)
    footer = QVBoxLayout()
    footer.setContentsMargins(0, 2, 0, 0)
    footer.setSpacing(3)
    self.footer_brand = label('', 'footerBrand')
    self.footer_brand.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    self.footer_version = label('', 'version')
    self.footer_version.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    footer.addWidget(self.footer_brand)
    footer.addWidget(self.footer_version)
    sl.addLayout(footer)
    self.update_footer()
    shell = QScrollArea()
    shell.setObjectName('sidebarScroll')
    shell.viewport().setObjectName('sidebarViewport')
    shell.viewport().setAttribute(Qt.WA_StyledBackground, True)
    shell.setWidgetResizable(True)
    shell.setFixedWidth(224)
    shell.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    shell.setWidget(side)
    return shell


def build_main_area(self):
    main = QWidget()
    main.setObjectName('canvas')
    ml = QVBoxLayout(main)
    ml.setContentsMargins(24, 20, 24, 6)
    ml.setSpacing(9)
    self.organization_back = button('', self.back_to_organization, 'quiet')
    ml.addWidget(self.organization_back, 0, Qt.AlignLeft)
    self.organization_back.hide()
    build_header(self, ml)
    self.series_summary = label('', 'muted', True)
    ml.addWidget(self.series_summary)
    self.series_summary.hide()
    build_loan_tabs(self, ml)
    build_toolbar(self, ml)
    build_filters(self, ml)
    build_results(self, ml)
    return main


def build_header(self, ml):
    # Header: title + a quiet, compact textual library summary. No metric tiles.
    top = QHBoxLayout()
    top.setSpacing(16)
    title_area = QVBoxLayout()
    title_area.setSpacing(3)
    self.heading = ElidedLabel('', 'heading')
    title_area.addWidget(self.heading)
    stats = QHBoxLayout()
    stats.setContentsMargins(0, 0, 0, 0)
    stats.setSpacing(9)
    self.metrics = {}
    self.metric_captions = {}
    for i, (k, caption) in enumerate([('all', tx('kitap', 'books')), ('in_progress', tx('okunuyor', 'reading')), ('read', tx('okundu', 'read')), ('unread', tx('okunacak', 'to read'))]):
        if i:
            dot = label('·', 'headerDot')
            stats.addWidget(dot)
        metric = with_icon(
            button('', lambda checked=False, key=k: self.select_metric(key), 'headerMetric', caption),
            k,
            self.theme,
            size=14
        )
        metric.setCheckable(True)
        metric.setFixedHeight(25)
        metric.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.metrics[k] = metric
        self.metric_captions[k] = caption
        stats.addWidget(metric)
    stats.addStretch(1)
    title_area.addLayout(stats)
    top.addLayout(title_area, 1)
    add = with_icon(
        button(text('add_book'), self.add_book, 'primary', tx('Kitap ekle (Ctrl+N)', 'Add book (Ctrl+N)')),
        'plus',
        self.theme,
        True,
        size=17
    )
    add.setFixedHeight(40)
    add.setMinimumWidth(116)
    self.journal_btn = with_icon(button('', self.open_journal, 'quiet', tx('Notlar ve alıntılar', 'Notes & quotes')), 'journal', self.theme, size=20)
    self.journal_btn.setFixedSize(40, 40)
    self.global_search_btn = with_icon(button('',self.open_global_search,'quiet',tx('Hızlı arama (Ctrl+K)','Quick search (Ctrl+K)')),'search',self.theme,size=20)
    self.global_search_btn.setFixedSize(40,40)
    top.addWidget(self.global_search_btn,0,Qt.AlignTop)
    top.addWidget(self.journal_btn, 0, Qt.AlignTop)
    top.addWidget(add, 0, Qt.AlignTop)
    self.add_btn = add
    ml.addLayout(top)
    ml.addSpacing(4)


def build_loan_tabs(self, ml):
    self.loan_tabs_panel = QWidget()
    row = QHBoxLayout(self.loan_tabs_panel)
    row.setContentsMargins(0, 2, 0, 6)
    row.setSpacing(12)
    self.loan_tab_buttons = {}
    for key, caption in loan_tabs():
        tab = button(caption, lambda checked=False, k=key: self.select_loan_tab(k), 'loanTab')
        tab.setCheckable(True)
        tab.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        tab.setMinimumWidth(82)
        row.addWidget(tab)
        self.loan_tab_buttons[key] = tab
    row.addStretch()
    self.loan_tabs_panel.hide()
    ml.addWidget(self.loan_tabs_panel)


def build_toolbar(self, ml):
    # One toolbar row, directly on the canvas, no surrounding box or nested cards.
    toolbar = QHBoxLayout()
    toolbar.setContentsMargins(0, 0, 0, 0)
    toolbar.setSpacing(10)
    self.search = QLineEdit(self.query)
    self.search.setObjectName('librarySearch')
    self.search.setFixedHeight(40)
    self.search.setMinimumWidth(126)
    self.search.setPlaceholderText(tx('Kütüphanende ara…', 'Search your library…'))
    self.search_action = self.search.addAction(ui_icon('search', self.theme), QLineEdit.LeadingPosition)
    self.search.setClearButtonEnabled(True)
    self.search.setAccessibleName(text('search_placeholder'))
    self.search.setToolTip(safe_tooltip(tx('Kitap, yazar, ISBN, seri, etiket, not ve alıntı ara (Ctrl+F)', 'Search titles, authors, ISBNs, series, tags, notes and quotes (Ctrl+F)')))
    self.search.textChanged.connect(self.search_changed)
    toolbar.addWidget(self.search, 1)
    self.sort_combo = combo([(text(k), k) for k in (*SORT_KEYS, 'sort_series')])
    set_combo(self.sort_combo, self.sort)
    self.sort_combo.setAccessibleName(text('sort_by'))
    self.sort_combo.setObjectName('sortControl')
    self.sort_combo.setFixedHeight(40)
    self.sort_combo.setMinimumWidth(132)
    self.sort_combo.currentIndexChanged.connect(self.sort_changed)
    toolbar.addWidget(self.sort_combo)
    self.filter_toggle = button(
        '',
        role='filterToggle',
        tip=tx('Filtreleri aç/kapat', 'Expand or collapse filters')
    )
    self.filter_toggle.setLayoutDirection(Qt.RightToLeft)
    self.filter_toggle.setCheckable(True)
    self.filter_toggle.setChecked(self.filters_expanded)
    self.filter_toggle.setFixedHeight(40)
    self.filter_toggle.setMinimumWidth(102)
    self.filter_toggle.toggled.connect(self.toggle_filters)
    toolbar.addWidget(self.filter_toggle)
    tool_sep = QFrame()
    tool_sep.setObjectName('toolSeparator')
    tool_sep.setFixedSize(1, 24)
    toolbar.addWidget(tool_sep)
    group = QFrame()
    group.setObjectName('viewGroup')
    group.setFixedHeight(40)
    gl = QHBoxLayout(group)
    gl.setContentsMargins(3, 3, 3, 3)
    gl.setSpacing(2)
    self.grid_btn = with_icon(
        button('', lambda: self.set_view('grid'), 'viewToggle', tx('Kapak görünümü', 'Cover view')),
        'grid',
        self.theme,
        size=18
    )
    self.grid_btn.setCheckable(True)
    self.grid_btn.setFixedSize(34, 34)
    gl.addWidget(self.grid_btn)
    self.table_btn = with_icon(
        button('', lambda: self.set_view('table'), 'viewToggle', tx('Tablo görünümü', 'Table view')),
        'table',
        self.theme,
        size=18
    )
    self.table_btn.setCheckable(True)
    self.table_btn.setFixedSize(34, 34)
    gl.addWidget(self.table_btn)
    self.shelf_btn = with_icon(button('', lambda: self.set_view('shelf'), 'viewToggle', tx('Kitaplık görünümü', 'Shelf view')), 'shelf', self.theme, size=18)
    self.shelf_btn.setCheckable(True)
    self.shelf_btn.setFixedSize(34, 34)
    gl.addWidget(self.shelf_btn)
    toolbar.addWidget(group)
    ml.addLayout(toolbar)


def build_filters(self, ml):
    self.filter_panel = QFrame()
    self.filter_panel.setObjectName('filterSurface')
    fl = QGridLayout(self.filter_panel)
    self.filter_layout = fl
    self.filter_cells = []
    fl.setContentsMargins(10, 9, 10, 9)
    fl.setSpacing(8)
    self.filter_widgets = {}
    self.filter_labels = {}
    for i, (key, name) in enumerate(filter_fields()):
        cell = QWidget()
        l = QVBoxLayout(cell)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(4)
        self.filter_labels[key] = label(name, 'eyebrow')
        l.addWidget(self.filter_labels[key])
        w = combo([])
        w.setMinimumContentsLength(7)
        w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        w.setAccessibleName(name)
        l.addWidget(w)
        fl.addWidget(cell, i // 3, i % 3)
        self.filter_cells.append(cell)
        self.filter_widgets[key] = w
        w.currentIndexChanged.connect(lambda ix, k=key: self.filter_changed(k))
    clear = button(tx('Temizle', 'Clear'), self.clear_filters, 'quiet')
    self.filter_clear = clear
    index = len(self.filter_cells)
    fl.addWidget(clear, index // 3, index % 3, Qt.AlignBottom)
    self.save_filter_collection = button(tx('Koleksiyon olarak kaydet', 'Save as collection'), self.save_filters_as_collection, 'quiet')
    fl.addWidget(self.save_filter_collection, index // 3 + 1, 0, 1, 3)
    ml.addWidget(self.filter_panel)
    self.filter_panel.setVisible(self.filters_expanded)
    ml.addSpacing(2)
    ml.addWidget(divider())


def build_results(self, ml):
    # Keep the results area independent of the wider header/toolbar spacing.
    results = QVBoxLayout()
    results.setContentsMargins(0, 0, 0, 0)
    results.setSpacing(4)
    ml.addLayout(results, 1)
    ml = results
    self.pagination_header = QWidget()
    self.pagination_header.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    countrow = QHBoxLayout(self.pagination_header)
    countrow.setContentsMargins(0, 0, 0, 0)
    countrow.setSpacing(4)
    # Compact text controls, without overriding theme colours or focus styles.
    row_height = max(26, self.fontMetrics().height() + 6)
    def compact_control(control, square=False):
        # QSS geometry is applied again when the button is polished (including
        # theme changes). Keep its content-box limits consistent with the
        # QWidget fixed size: one pixel of border on each side, no vertical
        # padding. Otherwise a min-height of zero can reset the fixed minimum.
        content_height = row_height - 2
        geometry = (f'min-height: {content_height}px; max-height: {content_height}px; '
                    f'border-width: 1px; padding: 0px {0 if square else 6}px;')
        if square:
            geometry += f' min-width: {content_height}px; max-width: {content_height}px;'
        control.setStyleSheet('QPushButton { ' + geometry + ' }')
        control.ensurePolished()
        if square:
            control.setFixedSize(row_height, row_height)
        else:
            control.setFixedHeight(row_height)

    self.count = label('', 'resultCount')
    countrow.addWidget(self.count)
    self.active_filter_label = label('', 'muted')
    countrow.addWidget(self.active_filter_label)
    self.clear_active = button(tx('Temizle', 'Clear'), self.clear_filters, 'quiet')
    countrow.addWidget(self.clear_active)
    countrow.addStretch()
    self.undo_reopen = with_icon(button('', self.show_undo, 'smallIcon', tx('Son silme bildirimini göster', 'Show last deletion')), 'undo', self.theme, size=16)
    compact_control(self.undo_reopen, square=True)
    self.undo_reopen.hide()
    countrow.addWidget(self.undo_reopen)
    self.select_btn = button(tx('Seç', 'Select'), self.toggle_selection, 'quiet')
    self.select_btn.setCheckable(True)
    countrow.addWidget(self.select_btn)
    self.smart_edit = button(tx('Kurallar', 'Rules'), self.edit_collection, 'quiet')
    countrow.addWidget(self.smart_edit)
    self.list_delete = button(tx('Listeyi sil', 'Delete list'), self.delete_list, 'danger')
    countrow.addWidget(self.list_delete)
    for control in (self.clear_active, self.select_btn, self.smart_edit, self.list_delete):
        compact_control(control)
    ml.addWidget(self.pagination_header)
    self.chip_scroll = QScrollArea()
    self.chip_scroll.setFrameShape(QFrame.NoFrame)
    self.chip_scroll.setWidgetResizable(True)
    self.chip_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.chip_scroll.setFixedHeight(48)
    chip_body = QWidget()
    self.chip_layout = QHBoxLayout(chip_body)
    self.chip_layout.setContentsMargins(0, 0, 0, 0)
    self.chip_layout.setSpacing(5)
    self.chip_scroll.setWidget(chip_body)
    ml.addWidget(self.chip_scroll)
    self.chip_scroll.hide()
    self.bulk_panel = QFrame()
    self.bulk_panel.setObjectName('actionPanel')
    bulk = QHBoxLayout(self.bulk_panel)
    bulk.setContentsMargins(8, 4, 8, 4)
    self.selection_label = label('', 'section')
    bulk.addWidget(self.selection_label)
    self.select_page_btn = button(tx('Bu sayfayı seç', 'Select page'), self.select_page, 'quiet')
    bulk.addWidget(self.select_page_btn)
    self.select_all_btn = button(tx('Tümünü seç', 'Select all'), self.select_all, 'quiet')
    bulk.addWidget(self.select_all_btn)
    bulk.addStretch()
    self.bulk_edit_btn = button(tx('Düzenle', 'Edit'), self.bulk_edit)
    self.bulk_delete_btn = button(tx('Sil', 'Delete'), self.bulk_delete, 'danger')
    bulk.addWidget(self.bulk_edit_btn)
    bulk.addWidget(self.bulk_delete_btn)
    ml.addWidget(self.bulk_panel)
    self.bulk_panel.hide()
    self.undo_panel = QFrame()
    self.undo_panel.setObjectName('actionPanel')
    undo = QHBoxLayout(self.undo_panel)
    undo.setContentsMargins(8, 4, 8, 4)
    self.undo_label = label('', 'muted')
    undo.addWidget(self.undo_label, 1)
    self.undo_btn = button(tx('Geri al', 'Undo'), self.undo_delete, 'quiet')
    undo.addWidget(self.undo_btn)
    self.undo_close = with_icon(button('', self.dismiss_undo, 'smallIcon', tx('Bildirimi kapat', 'Dismiss notification')), 'close', self.theme, size=14)
    self.undo_close.setFixedSize(28, 28)
    undo.addWidget(self.undo_close)
    ml.addWidget(self.undo_panel)
    self.undo_panel.hide()
    self.stack = QStackedWidget()
    ml.addWidget(self.stack, 1)
    self.scroll = QScrollArea()
    self.scroll.viewport().setObjectName("gridViewport")
    self.scroll.viewport().setAttribute(Qt.WA_StyledBackground, True)
    self.scroll.setWidgetResizable(True)
    self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.grid_body = QWidget()
    self.grid_body.setObjectName('canvas')
    self.grid = QGridLayout(self.grid_body)
    self.grid.setContentsMargins(0, 0, 0, 0)
    self.grid.setSpacing(GRID_GAP)
    self.grid.setSizeConstraint(QLayout.SetNoConstraint)
    self.grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
    self.scroll.setWidget(self.grid_body)
    self.stack.addWidget(self.scroll)
    self.table = LibraryTable(self)
    self.table.setHorizontalHeaderLabels([tx('Kitap', 'Book'), tx('Yazar', 'Author'), tx('Kategori', 'Category'), tx('Durum', 'Status'), tx('Dil', 'Language'), tx('Sahiplik', 'Ownership')])
    self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
    self.table.setSelectionMode(QAbstractItemView.SingleSelection)
    self.table.setAlternatingRowColors(True)
    self.table.setShowGrid(False)
    self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    self.table.verticalHeader().hide()
    self.table.verticalHeader().setDefaultSectionSize(52)
    self.table.horizontalHeader().setToolTip(safe_tooltip(tx('Sütunları seçmek için sağ tıklayın', 'Right-click to choose columns')))
    self.table.setIconSize(QSize(28, 40))
    self.table.cellDoubleClicked.connect(lambda r, c: self.open_book(self.shown[r]) if not self.selecting else None)
    self.table.itemChanged.connect(self.table_selection_changed)
    self.table.setContextMenuPolicy(Qt.CustomContextMenu)
    self.table.customContextMenuRequested.connect(self.table_menu)
    self.stack.addWidget(self.table)
    self.table_open = QShortcut(QKeySequence('Return'), self.table)
    self.table_open.setContext(Qt.WidgetShortcut)
    self.table_open.activated.connect(self.open_selected)
    empty = QFrame()
    empty.setObjectName('emptyState')
    el = QVBoxLayout(empty)
    el.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
    el.setSpacing(12)
    emblem = QLabel()
    emblem.setPixmap(ui_icon('in_progress', self.theme).pixmap(QSize(42, 42)))
    emblem.setAlignment(Qt.AlignCenter)
    el.addWidget(emblem)
    self.empty_emblem = emblem
    self.empty_title = label('', 'headline')
    self.empty_title.setAlignment(Qt.AlignCenter)
    el.addWidget(self.empty_title)
    self.empty_text = label('', 'muted', True)
    self.empty_text.setAlignment(Qt.AlignCenter)
    el.addWidget(self.empty_text)
    self.empty_btn = button('', self.empty_action, 'primary')
    el.addWidget(self.empty_btn, 0, Qt.AlignCenter)
    self.stack.addWidget(empty)
    from library_navigation_ui import ShelfView
    self.shelf_view = ShelfView(self)
    self.stack.addWidget(self.shelf_view)
    ml.insertWidget(ml.indexOf(self.stack), self.shelf_view.toolbar)
    self.page_info = label('', 'muted')
    countrow.addWidget(self.page_info)
    self.prev = button('‹', lambda: self.change_page(-1), 'quiet', tx('Önceki sayfa', 'Previous page'))
    self.next = button('›', lambda: self.change_page(1), 'quiet', tx('Sonraki sayfa', 'Next page'))
    for control in (self.prev, self.next):
        compact_control(control, square=True)
        countrow.addWidget(control)

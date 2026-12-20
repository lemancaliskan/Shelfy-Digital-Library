"""Shelfy color system, native palette and Qt styles."""
from pathlib import Path
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from assets_manager import PRIMARY_COLOR, ACCENT_COLOR, HOVER_COLOR, BORDER_COLOR
from accessibility import selection_foreground

ROOT = Path(__file__).resolve().parent

PALETTES = {
    'Light': dict(bg='#FFFFFF', surface='#FFFFFF', text='#21192F', muted='#6E667B', border='#E9E5EF',
        accent=PRIMARY_COLOR, soft='#F1EDF9', onsoft=ACCENT_COLOR,
        cover='#F4F1F8', danger='#A52949', card='#FFFFFF', cardedge='#EEEAF3',
        glow=BORDER_COLOR, title='#21192F', sidebar='#F8F6FC', scroll='#C8C3D0'),
    'Dark': dict(bg='#17151B', surface='#23202B', text='#F1EDF6', muted='#B4ACBF', border='#37323F',
        accent=HOVER_COLOR, soft='#302A40', onsoft='#E8E2FF',
        cover='#2B2634', danger='#FFB0BC', card='#211E28', cardedge='#2E2937',
        glow=HOVER_COLOR, title='#F5F2FB', sidebar='#1D1924', scroll='#554F60'),
}


def apply_palette(theme):
    """Set Qt's native palette as well as QSS: popup windows have their own surfaces."""
    p = PALETTES[theme]
    palette = QPalette()
    roles = {'Window': 'bg', 'WindowText': 'text', 'Base': 'surface', 'AlternateBase': 'bg',
             'Text': 'text', 'Button': 'surface', 'ButtonText': 'text', 'ToolTipBase': 'surface',
             'ToolTipText': 'text', 'Highlight': 'soft', 'HighlightedText': 'onsoft',
             'PlaceholderText': 'muted', 'Link': 'accent', 'LinkVisited': 'accent', 'Mid': 'border'}
    for role, key in roles.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(p[key]))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(p['muted']))
    QApplication.instance().setPalette(palette)


def stylesheet(theme):
    p = PALETTES[theme]
    fg = '#FFFFFF'
    selected_fg = selection_foreground(p['accent'])
    arrow = (ROOT / 'assets' / ('chevron_dark.svg' if theme == 'Dark' else 'chevron_light.svg')).as_posix()
    up = (ROOT / 'assets' / f'toggle_up_{theme.lower()}.svg').as_posix()
    down = (ROOT / 'assets' / f'toggle_down_{theme.lower()}.svg').as_posix()
    check = (ROOT / 'assets' / 'check.svg').as_posix()
    return f'''
    QWidget {{ color:{p['text']}; font-family:"Segoe UI", "Noto Sans", sans-serif; font-size:13px; }}
    QMainWindow, QWidget#canvas {{ background:{p['bg']}; }}
    QFrame#sidebar {{ background:{p['sidebar']}; border-radius:0; border-left:0; border-top:0; border-bottom:0; border-right:1px solid {p['border']}; }}
    QScrollArea#sidebarScroll, QWidget#sidebarViewport {{ background:{p['sidebar']}; border:0; }}
    QWidget#listBody, QWidget#listViewport, QScrollArea#collectionScroll {{ background:{p['sidebar']}; border:0; }}
    QWidget#cardSlot {{ background:transparent; }}
    QWidget#gridViewport {{ background:{p['bg']}; }}
    QLabel {{ background:transparent; border:0; }}
    QLabel#muted {{ color:{p['muted']}; }}
    QLabel#headline {{ font-size:24px; font-weight:700; }}
    QLabel#pill {{ background:{p['soft']}; color:{p['onsoft']}; border-radius:8px; padding:4px 8px; font-size:11px; font-weight:600; }}
    QPushButton {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:8px; padding:7px 12px; min-height:20px; }}
    QPushButton:hover {{ background:{p['soft']}; color:{p['onsoft']}; }}
    QPushButton:focus, QLineEdit:focus, QComboBox:focus {{ border:2px solid {p['accent']}; }}
    QPushButton:disabled {{ color:{p['muted']}; background:{p['bg']}; }}
    QPushButton#nav:hover {{ background:{p['soft']}; color:{p['onsoft']}; }}
    QPushButton#danger {{ color:{p['danger']}; }}
    QFrame#readingHomeBook {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:10px; }}
    QFrame#homeSummary {{ background:transparent; border:0; }}
    QPushButton#homeMetricPanel {{ background:transparent; border:1px solid transparent; border-radius:7px; padding:6px 10px; min-height:0; text-align:left; font-size:14px; font-weight:600; color:{p['accent']}; }}
    QPushButton#homeMetricPanel:hover {{ background:{p['soft']}; border:1px solid transparent; }}
    QPushButton#homeMetricPanel:focus {{ background:{p['soft']}; border:1px solid {p['accent']}; }}
    QLabel#homeQueueRange {{ color:{p['muted']}; font-size:12px; }}
    QLabel#homeQueuePosition {{ color:{p['accent']}; font-size:12px; font-weight:600; }}
    QFrame#homeQueuePanel {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:10px; }}
    QFrame#homeQueueBook {{ background:transparent; border:0; border-radius:7px; }}
    QFrame#homeQueueBook:hover {{ background:{p['soft']}; }}
    QLabel#homeBookTitle[spotlight="true"] {{ font-size:17px; font-weight:600; color:{p['title']}; }}
    QLabel#homeCoverTitle {{ font-size:13px; font-weight:600; color:{p['title']}; }}
    QLabel#homeCoverAuthor {{ font-size:12px; color:{p['muted']}; }}
    QWidget#homeCoverTile {{ background:transparent; }}
    QPushButton#homePageArrow {{ background:transparent; border:1px solid {p['border']}; border-radius:6px; padding:0; min-height:0; font-size:20px; color:{p['accent']}; }}
    QPushButton#homePageArrow:hover {{ background:{p['soft']}; }}
    QPushButton#homePageArrow:focus {{ border:1px solid {p['accent']}; }}
    QPushButton#homePageArrow:disabled {{ color:{p['muted']}; background:transparent; }}
    QLabel#homeSection {{ font-size:16px; font-weight:600; color:{p['title']}; }}
    QLabel#homeBookTitle {{ font-size:14px; font-weight:600; color:{p['title']}; }}
    QFrame#shelfLine {{ background:{p['border']}; border:0; border-radius:2px; }}
    QLabel#shelfGroupTitle {{ font-size:16px; font-weight:600; color:{p['title']}; }}
    QLabel#shelfTitle {{ font-size:12px; color:{p['text']}; }}
    QWidget#shelfBookTile {{ background:transparent; }}
    QWidget#shelfBookTile QPushButton#coverButton:hover {{ background:{p['soft']}; border-color:{p['border']}; }}
    QWidget#shelfBookTile QPushButton#coverButton:focus {{ border-color:{p['accent']}; }}
    QListWidget#discoveryResults::item {{ padding:10px 8px; border-bottom:1px solid {p['border']}; }}
    QListWidget#journalResults::item {{ padding:9px 6px; border-bottom:1px solid {p['border']}; }}
    QListWidget#queueResults::item {{ padding:8px; border-bottom:1px solid {p['border']}; }}
    QPushButton#quiet {{ border:1px solid transparent; background:transparent; color:{p['muted']}; padding:5px 7px; }}
    QPushButton#quiet:hover {{ color:{p['onsoft']}; background:{p['soft']}; }}
    QPushButton#quiet:focus, QPushButton#viewToggle:focus, QPushButton#bookMenuButton:focus {{ border:1px solid {p['accent']}; }}
    QPushButton#bookTitleButton:hover {{ color:{p['title']}; border-color:{p['cardedge']}; }}
    QPushButton#coverButton {{ background:transparent; border:1px solid transparent; padding:0; min-height:0; }}
    QPushButton#coverButton:focus {{ border-color:{p['accent']}; }}
    QPushButton#bookMenuButton:hover {{ background:{p['soft']}; }}
    QPushButton:checked {{ background:{p['soft']}; color:{p['onsoft']}; border-color:{p['accent']}; }}
    QPlainTextEdit, QListWidget {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:8px; padding:6px; selection-background-color:{p['soft']}; selection-color:{p['onsoft']}; }}
    QTabWidget::pane {{ border:1px solid {p['border']}; border-radius:8px; }}
    QTabBar::tab {{ padding:9px 15px; color:{p['muted']}; }}
    QTabBar::tab:selected {{ color:{p['accent']}; border-bottom:2px solid {p['accent']}; }}
    QTabWidget#detailTabs::pane {{ border:0; border-top:1px solid {p['border']}; border-radius:0; background:{p['bg']}; }}
    QTabWidget#detailTabs QTabBar::tab {{ background:transparent; border:0; border-bottom:2px solid transparent; padding:9px 16px; color:{p['muted']}; margin:0 2px 0 0; }}
    QTabWidget#detailTabs QTabBar::tab:selected {{ background:transparent; border:0; border-bottom:2px solid {p['accent']}; color:{p['accent']}; font-weight:600; }}
    QTabWidget#detailTabs QTabBar::tab:hover:!selected {{ background:{p['soft']}; color:{p['onsoft']}; }}
    QFrame#detailHero {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:12px; }}
    QLabel#detailTitle {{ font-size:23px; font-weight:700; }}
    QLabel#detailSection {{ font-size:13px; font-weight:600; }}
    QPushButton#detailAuthor {{ background:transparent; color:{p['muted']}; border:1px solid transparent; padding:0; min-height:18px; text-align:left; }}
    QPushButton#detailAuthor:hover {{ color:{p['accent']}; }}
    QPushButton#detailAuthor:focus {{ border:1px solid {p['accent']}; }}
    QPushButton#detailMore, QPushButton#ratingStar {{ background:transparent; border:1px solid transparent; padding:0; min-height:0; border-radius:6px; }}
    QPushButton#detailMore::menu-indicator {{ image:none; width:0; }}
    QPushButton#detailMore:hover, QPushButton#ratingStar:hover {{ background:{p['soft']}; }}
    QPushButton#detailMore:focus, QPushButton#ratingStar:focus {{ border:1px solid {p['accent']}; }}
    QPushButton#detailDelete {{ background:transparent; color:{p['danger']}; border:1px solid transparent; }}
    QPushButton#detailDelete:hover {{ background:{p['soft']}; color:{p['danger']}; }}
    QPushButton#detailDelete:focus {{ border:1px solid {p['danger']}; }}
    QFrame#actionPanel {{ background:{p['soft']}; border:1px solid {p['border']}; border-radius:8px; }}
    QListWidget#deletedBooksList {{ outline:0; }}
    QListWidget#deletedBooksList::item {{ padding:6px 8px; border:0; border-radius:4px; }}
    QListWidget#deletedBooksList::item:hover {{ background:{p['soft']}; color:{p['onsoft']}; }}
    QListWidget#deletedBooksList::item:selected, QListWidget#deletedBooksList::item:selected:active, QListWidget#deletedBooksList::item:selected:!active {{ background:{p['soft']}; color:{p['onsoft']}; border:0; }}
    QListWidget#deletedBooksList::item:focus {{ outline:0; border:0; }}
    QLineEdit {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']}; border-radius:10px; padding:9px 11px; min-height:18px; selection-background-color:{p['accent']}; selection-color:{selected_fg}; }}
    QScrollArea {{ background:transparent; border:0; }}
    QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background:{p['muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height:0; width:0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
    QScrollBar:horizontal {{ background:transparent; height:9px; margin:1px 2px; }}
    QTableWidget {{ background:{p['surface']}; alternate-background-color:{p['bg']}; border:1px solid {p['border']}; border-radius:8px; gridline-color:{p['border']}; selection-background-color:{p['soft']}; selection-color:{p['onsoft']}; }}
    QTableWidget#libraryTable {{ outline:0; }}
    QTableWidget#libraryTable:focus {{ border:1px solid {p['accent']}; }}
    QTableWidget#libraryTable::item:selected {{ background:{p['soft']}; color:{p['onsoft']}; border:0; }}
    QHeaderView::section {{ background:{p['surface']}; color:{p['muted']}; border:0; border-bottom:1px solid {p['border']}; padding:10px; font-weight:600; }}
    QCheckBox {{ spacing:9px; padding:5px; }}
    QCheckBox::indicator {{ width:17px; height:17px; border:1px solid {p['muted']}; border-radius:4px; background:{p['surface']}; }}
    QCheckBox::indicator:checked {{ background:{PRIMARY_COLOR}; border-color:{PRIMARY_COLOR}; image:url("{check}"); }}
    QCheckBox::indicator:focus {{ border:2px solid {p['accent']}; }}
    QPlainTextEdit:focus, QTextEdit:focus, QListWidget:focus, QTreeWidget:focus {{ border:1px solid {p['accent']}; }}
    QTabBar::tab:focus {{ border-top:2px solid {p['accent']}; }}
    QTabWidget#detailTabs QTabBar::tab:focus {{ border-top:2px solid {p['accent']}; }}
    QToolTip {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']}; padding:5px; }}
    QPushButton#smallIcon {{ border:1px solid transparent; background:transparent; padding:0; min-height:0; border-radius:6px; }}
    QPushButton#smallIcon:hover, QPushButton#collectionToggle:hover {{ background:{p['soft']}; }}
    QPushButton#smallIcon:focus, QPushButton#collectionToggle:focus {{ border-color:{p['accent']}; }}
    QPushButton#collectionToggle {{ border:1px solid transparent; background:transparent; min-height:0; border-radius:6px; text-align:left; padding:0 5px; color:{p['muted']}; font-size:11px; font-weight:600; }}
    QPushButton#prefButton:hover {{ background:{p['soft']}; }}
    QLabel#footerBrand {{ color:{p['accent']}; font-size:13px; font-weight:600; padding:0; }}
    QProgressBar#readingProgress {{ background:{p['border']}; border:0; border-radius:3px; }}
    QProgressBar#readingProgress::chunk {{ background:{p['accent']}; border-radius:3px; }}
    QSpinBox {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']}; border-radius:8px; padding:5px 26px 5px 8px; min-height:22px; }}
    QSpinBox#plainSpin {{ padding:5px 8px; }}
    QSpinBox:focus {{ border:1px solid {p['accent']}; }}
    QSpinBox::up-button {{ subcontrol-origin:border; subcontrol-position:top right; width:24px; border:0; border-top-right-radius:7px; background:transparent; }}
    QSpinBox::down-button {{ subcontrol-origin:border; subcontrol-position:bottom right; width:24px; border:0; border-bottom-right-radius:7px; background:transparent; }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background:{p['soft']}; }}
    QSpinBox::up-arrow {{ image:url("{up}"); width:14px; height:14px; }}
    QSpinBox::down-arrow {{ image:url("{down}"); width:14px; height:14px; }}
    QSpinBox::up-button:disabled, QSpinBox::down-button:disabled {{ background:transparent; }}
    QLineEdit#readingDate {{ padding:6px 7px; border-radius:8px; }}
    QCalendarWidget#readingCalendar QWidget {{ alternate-background-color:{p['surface']}; }}
    QCalendarWidget#readingCalendar QWidget#qt_calendar_navigationbar {{ background:{p['soft']}; border-radius:7px; }}
    QCalendarWidget#readingCalendar QToolButton {{ color:{p['text']}; background:transparent; border:0; border-radius:5px; padding:5px; }}
    QCalendarWidget#readingCalendar QSpinBox {{ padding:2px 24px 2px 5px; min-height:16px; }}
    QCalendarWidget#readingCalendar QToolButton:hover {{ background:{p['border']}; }}
    QCalendarWidget#readingCalendar QAbstractItemView {{ background:{p['surface']}; color:{p['text']}; selection-background-color:{p['accent']}; selection-color:{selected_fg}; border:0; outline:0; }}
    QLabel#version {{ color:{p['muted']}; font-size:11px; font-weight:400; padding:0; }}
    QLabel#dialogTitle {{ font-size:21px; font-weight:700; }}
    QPushButton#viewToggle {{ min-height:0; padding:0; background:transparent; border:1px solid transparent; border-radius:6px; }}
    QPushButton#viewToggle:hover {{ background:{p['soft']}; }}
    QComboBox {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']}; min-height:18px; selection-background-color:{p['accent']}; selection-color:{selected_fg}; combobox-popup:0; padding:6px 26px 6px 10px; border-radius:8px; }}
    QComboBox::drop-down {{ subcontrol-origin:border; subcontrol-position:top right; width:26px; border:0; }}
    QComboBox::down-arrow {{ image:url("{arrow}"); width:14px; height:14px; }}
    QListView#comboPopup::item:selected, QListView#comboPopup::item:hover {{ background:{p['soft']}; color:{p['onsoft']}; }}
    QMenu::item {{ padding:8px 22px 8px 12px; border-radius:5px; min-height:18px; }}
    QMenu::item:selected {{ background:{p['soft']}; color:{p['onsoft']}; }}
    QMenu::item:disabled {{ color:{p['muted']}; background:transparent; }}
    QMenu::separator {{ height:1px; background:{p['border']}; margin:4px 8px; }}
    QDialog {{ background:{p['bg']}; }}
    QDialog QPushButton {{ min-height:22px; }}
    QFrame#dialogDivider {{ background:{p['border']}; border:0; }}
    QScrollArea#dialogScroll, QWidget#dialogViewport, QWidget#dialogSurface {{ background:{p['bg']}; border:0; border-radius:0; }}
    QCheckBox#collectionCheck {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']}; border-radius:8px; padding:9px 10px; spacing:10px; }}
    QCheckBox#collectionCheck:hover {{ background:{p['soft']}; }}
    QCheckBox#collectionCheck:checked, QCheckBox#collectionCheck:focus {{ border-color:{p['accent']}; }}
    QStatusBar {{ background:{p['bg']}; color:{p['muted']}; }}
    QLabel#section {{ font-size:15px; font-weight:600; }}
    QLabel#eyebrow {{ color:{p['muted']}; font-size:11px; font-weight:600; }}
    QPushButton#nav {{ background:transparent; text-align:left; min-height:30px; font-size:13px; border:1px solid transparent; border-left:3px solid transparent; padding:0 10px; border-radius:7px; }}
    QPushButton#nav:checked {{ border:1px solid transparent; font-weight:600; background:{p['soft']}; border-left-color:{p['accent']}; color:{p['onsoft']}; }}
    QPushButton#nav:focus {{ border:1px solid {p['accent']}; }}
    QPushButton#prefButton {{ padding:4px 8px; min-height:0; border-radius:8px; color:{p['text']}; background:transparent; border:1px solid transparent; }}
    QPushButton#prefButton:focus {{ border-color:{p['accent']}; }}
    QPushButton#primary {{ color:{fg}; font-weight:600; background:{PRIMARY_COLOR}; border:1px solid {PRIMARY_COLOR}; border-radius:9px; }}
    QPushButton#primary:hover {{ background:{ACCENT_COLOR}; border-color:{ACCENT_COLOR}; }}
    QPushButton#primary:focus {{ border-color:{BORDER_COLOR}; }}
    QFrame#organizationCard {{ background:{p['card']}; border:1px solid {p['cardedge']}; border-radius:12px; }}
    QPushButton#organizationTitle {{ background:transparent; border:1px solid transparent; padding:2px 0; text-align:left; font-size:15px; font-weight:600; color:{p['title']}; }}
    QPushButton#organizationTitle:hover {{ color:{p['accent']}; }}
    QPushButton#organizationTitle:focus, QPushButton#organizationTitle[dropTarget="true"] {{ border:1px solid {p['accent']}; background:{p['soft']}; }}
    QFrame#bookCard {{ background:{p['card']}; border:1px solid {p['cardedge']}; border-radius:14px; }}
    QPushButton#bookTitleButton {{ color:{p['title']}; background:transparent; border:1px solid transparent; text-align:left; padding:0; min-height:0; font-size:14px; font-weight:600; }}
    QPushButton#bookTitleButton:focus {{ border-color:{p['accent']}; }}
    QLabel#readingStatus {{ font-size:11px; font-weight:500; }}
    QPushButton#bookMenuButton {{ background:transparent; border:1px solid transparent; padding:0; min-height:0; color:{p['title']}; font-size:17px; border-radius:7px; }}
    QScrollBar:vertical {{ background:transparent; width:9px; margin:2px 1px; }}
    QScrollBar::handle:vertical {{ border-radius:3px; min-height:30px; background:{p['scroll']}; }}
    QScrollBar::handle:horizontal {{ border-radius:3px; min-width:30px; background:{p['scroll']}; }}
    QFrame#emptyState {{ background:transparent; border:0; }}
    QFrame#formSection {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:12px; }}
    QMenu {{ font-size:9.75pt; selection-background-color:{p['soft']}; selection-color:{p['onsoft']}; background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']}; border-radius:8px; padding:4px; }}
    QLabel#heading {{ font-size:28px; font-weight:700; color:{PRIMARY_COLOR if theme=='Light' else HOVER_COLOR}; }}
    QLabel#headerDot {{ color:{p['muted']}; font-size:12px; }}
    QLabel#resultCount {{ font-size:13px; font-weight:600; color:{p['muted']}; }}
    /* Loan tab: 24px content + 20px vertical padding + 2px underline = 46px. */
    QPushButton#nav[dropTarget="true"] {{ border:1px solid {p['accent']}; background:{p['soft']}; }}
    QPushButton#filterChip {{ min-height:0; padding:4px 9px; border:1px solid {p['border']}; border-radius:12px; background:{p['soft']}; color:{p['onsoft']}; }}
    QPushButton#loanTab {{ background:transparent; border:0; border-bottom:2px solid transparent; border-radius:0; padding:8px 19px 12px; color:{p['muted']}; font-size:13px; font-weight:500; min-height:24px; max-height:24px; }}
    QPushButton#loanTab:checked {{ background:transparent; border-bottom-color:{p['accent']}; color:{p['accent']}; }}
    QPushButton#loanTab:hover:!checked {{ background:{p['soft']}; color:{p['onsoft']}; }}
    QPushButton#loanTab:focus {{ background:{p['soft']}; border:0; border-bottom:2px solid transparent; color:{p['onsoft']}; }}
    QPushButton#loanTab:checked:focus {{ border-bottom:2px solid {p['accent']}; color:{p['accent']}; }}
    QPushButton#headerMetric {{ background:transparent; border:1px solid transparent; border-radius:5px; padding:0 4px; min-height:0; font-size:13px; font-weight:400; color:{p['muted']}; }}
    QPushButton#headerMetric:checked {{ background:transparent; border-color:transparent; color:{p['onsoft'] if theme=='Light' else '#C5B7F5'}; font-weight:400; }}
    QPushButton#headerMetric:hover {{ color:{p['onsoft']}; background:{p['soft']}; }}
    QPushButton#headerMetric:focus {{ border:1px solid {p['accent']}; }}
    QLineEdit#librarySearch {{ background:{p['cover']}; border:1px solid transparent; border-radius:9px; padding:0 10px; font-size:13px; }}
    QLineEdit#librarySearch:focus {{ border:1px solid {p['accent']}; }}
    QComboBox#sortControl {{ background:transparent; border:1px solid transparent; border-radius:8px; padding:0 25px 0 10px; font-size:13px; }}
    QPushButton#filterToggle {{ min-height:0; background:transparent; border:1px solid transparent; border-radius:8px; padding:0 8px; font-size:13px; }}
    QComboBox#sortControl:hover, QPushButton#filterToggle:hover, QPushButton#filterToggle:checked {{ background:{p['soft']}; border-color:transparent; color:{p['onsoft']}; }}
    QComboBox#sortControl:focus, QPushButton#filterToggle:focus {{ border-color:{p['accent']}; }}
    QFrame#toolSeparator {{ background:{p['border']}; border:0; }}
    QFrame#viewGroup {{ background:{p['cover']}; border:0; border-radius:9px; }}
    QPushButton#viewToggle:checked {{ color:{p['onsoft']}; border-color:{p['border']}; background:{p['surface']}; border:1px solid {p['border']}; }}
    QPushButton#viewToggle:focus {{ border-color:{p['accent']}; }}
    QFrame#filterSurface {{ background:{p['sidebar']}; border:1px solid {p['border']}; border-radius:10px; }}
    QFrame#filterSurface QComboBox {{ background:{p['surface']}; }}
    QFrame#shelfyComboContainer {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:0; }}
    QComboBox QAbstractItemView, QListView#comboPopup {{ color:{p['text']}; selection-background-color:{p['soft']}; selection-color:{p['onsoft']}; background:{p['surface']}; border:0; border-radius:0; padding:4px; outline:0; }}
    QListView#comboPopup::item {{ min-height:30px; padding:4px 8px; border-radius:5px; }}
    QPushButton#confirmDelete {{ background:{p['danger'] if theme=='Light' else '#A52949'}; color:#FFFFFF; border:1px solid transparent; border-radius:9px; font-weight:600; }}
    QPushButton#confirmDelete:hover {{ background:#86213B; color:#FFFFFF; }}
    QPushButton#confirmDelete:focus {{ border:2px solid {p['accent']}; }}
    '''

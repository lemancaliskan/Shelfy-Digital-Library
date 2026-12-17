"""Local reading controls, insights and display preferences."""
from datetime import date
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QSpinBox, QProgressBar, QListWidget, QScrollArea, QAbstractSpinBox, QGridLayout)
from modern_ui import tx, label, button, combo, set_combo, divider, dialog_footer, themed_scroll
from reading_features import FORMATS, MAX_PAGES, reading_of, current_session, insights
from theme import PALETTES
from date_input import DateInput

CARD_SIZES = {'small': 160, 'medium': 180, 'large': 220}
CARD_MODES = ('minimal', 'standard', 'detailed')


def format_caption(value):
    return dict(zip(FORMATS, [tx('Belirtilmedi', 'Not specified'), tx('Basılı kitap', 'Print'),
                              tx('E-kitap', 'E-book'), tx('Sesli kitap', 'Audiobook')])).get(value, '')


def progress_bar(value=0):
    bar = QProgressBar()
    bar.setObjectName('readingProgress')
    bar.setRange(0, 100)
    bar.setValue(value)
    bar.setTextVisible(False)
    bar.setFixedHeight(6)
    return bar


class ReadingEditor(QWidget):
    def __init__(self, parent, book, status):
        super().__init__(parent)
        self.book = book
        self.status = status
        self.reread = False
        reading = reading_of(book)
        session = current_session(book)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 12, 8, 4)
        layout.setSpacing(7)
        layout.addWidget(label(tx('Okuma ilerlemesi', 'Reading progress'), 'section'))
        form = QGridLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(7)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        self.format = combo([(format_caption(x), x) for x in FORMATS])
        set_combo(self.format, reading['format'])
        self.total = self.page_spin(reading['total_pages'], tx('Bilinmiyor', 'Unknown'))
        self.page = self.page_spin(session.get('page', 0), '0')
        theme = parent.app.theme
        self.started = DateInput(session.get('started_on', ''), theme)
        self.finished = DateInput(session.get('finished_on', ''), theme)
        fields = [(tx('Kitap formatı', 'Book format'), self.format, 0, 0),
                  (tx('Toplam sayfa', 'Total pages'), self.total, 1, 0),
                  (tx('Mevcut sayfa', 'Current page'), self.page, 1, 2),
                  (tx('Başlangıç tarihi', 'Start date'), self.started, 2, 0),
                  (tx('Bitiş tarihi', 'Finish date'), self.finished, 2, 2)]
        for caption, widget, row, column in fields:
            field_label = label(caption)
            field_label.setBuddy(widget)
            widget.setAccessibleName(caption)
            form.addWidget(field_label, row, column)
            form.addWidget(widget, row, column + 1, 1, 3 if row == 0 else 1)
        layout.addLayout(form)
        self.progress = progress_bar()
        self.progress_label = label('', 'muted')
        layout.addWidget(self.progress)
        layout.addWidget(self.progress_label)
        layout.addWidget(label(tx('Takvimden tarih seçebilir veya elle girebilirsin. Sayfa sayısı bilinmiyorsa boş bırak. Son sayfaya ulaşmak kitabı okundu olarak işaretler.',
                                  'Choose dates from the calendar or enter them manually. Leave unknown page totals at zero. Reaching the final page marks the book as read.'), 'muted', True))
        layout.addWidget(divider())
        row = QHBoxLayout()
        row.addWidget(label(tx('Okuma geçmişi', 'Reading history'), 'section'))
        row.addStretch()
        self.restart = button(tx('Yeniden oku', 'Read again'), self.start_again)
        self.restart.setAutoDefault(False)
        self.restart.setEnabled(book.get('reading_status') == 'read')
        row.addWidget(self.restart)
        layout.addLayout(row)
        self.history = QListWidget()
        self.history.setAccessibleName(tx('Okuma geçmişi', 'Reading history'))
        self.history.setMinimumHeight(90)
        layout.addWidget(self.history, 1)
        self.refresh_history()
        self.total.valueChanged.connect(self.refresh_progress)
        self.page.valueChanged.connect(self.refresh_progress)
        self.status.currentIndexChanged.connect(self.status_changed)
        self.refresh_progress()

    @staticmethod
    def page_spin(value, special):
        widget = QSpinBox()
        widget.setRange(0, MAX_PAGES)
        widget.setSpecialValueText(special)
        widget.setValue(value)
        widget.setMinimumHeight(36)
        widget.setKeyboardTracking(False)
        return widget

    def payload(self):
        return {'format': self.format.currentData(), 'total_pages': self.total.value(), 'page': self.page.value(),
                'started_on': self.started.date_text(), 'finished_on': self.finished.date_text(), 'reread': self.reread}

    def status_changed(self, *_):
        if self.status.currentData() != 'read' and self.book.get('reading_status') == 'read' and not self.reread:
            self.reread = True
            self.restart.setEnabled(False)
            self.page.setValue(0)
            self.started.set_date(date.today().isoformat() if self.status.currentData() == 'in_progress' else '')
            self.refresh_history()
        if self.status.currentData() != 'read':
            self.finished.clear()

    def start_again(self):
        self.reread = True
        self.restart.setEnabled(False)
        self.page.setValue(0)
        self.started.set_date(date.today().isoformat())
        self.finished.clear()
        set_combo(self.status, 'in_progress')
        self.refresh_history()

    def refresh_progress(self, *_):
        page, total = self.page.value(), self.total.value()
        percent = round(page * 100 / total) if total else 0
        self.progress.setVisible(bool(total))
        self.progress.setValue(min(100, percent))
        self.progress_label.setText((f'{page:,} / {total:,} · {min(100, percent)}%' if total else f'{page:,} {tx("sayfa", "pages")}'))
        if total and page > total:
            self.progress_label.setText(tx('Mevcut sayfa toplamı aşıyor.', 'Current page exceeds total.'))

    def refresh_history(self):
        self.history.clear()
        sessions = reading_of(self.book)['sessions']
        for index, session in reversed(list(enumerate(sessions, 1))):
            start = session.get('started_on') or '—'
            finish = session.get('finished_on') or '—'
            state = tx('Tamamlandı', 'Completed') if session.get('completed') else tx('Devam ediyor', 'In progress')
            self.history.addItem(f'{index}. {state} · {start} → {finish} · {session.get("page", 0)} {tx("sayfa", "pages")}')
        if not sessions:
            self.history.addItem(tx('Henüz tarihli okuma kaydı yok.', 'No reading history yet.'))
        if self.reread:
            self.history.insertItem(0, tx('Yeni okuma · Kaydettiğinde başlayacak', 'New reading · Starts on save'))


class MonthlyChart(QWidget):
    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.values = [0] * 12
        self.setMinimumHeight(150)
        self.setMaximumHeight(240)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        palette = PALETTES[self.theme]
        width = (self.width() - 24) / 12
        height = self.height() - 44
        painter.setPen(QColor(palette['border']))
        painter.drawLine(12, height+10, self.width()-12, height+10)
        if not any(self.values):
            painter.setPen(QColor(palette['muted']))
            painter.drawText(QRectF(12, 0, self.width()-24, height), Qt.AlignCenter,
                             tx('Henüz tarihli okuma kaydı yok.', 'No dated reading records yet.'))
        maximum = max(1, max(self.values))
        months = tx('O Ş M N M H T A E E K A', 'J F M A M J J A S O N D').split()
        for i, value in enumerate(self.values):
            x = 12 + i * width
            h = height * value / maximum
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(palette['accent']))
            if value:
                painter.drawRoundedRect(QRectF(x+width*.25, height+10-h, width*.5, h), 3, 3)
            painter.setPen(QColor(palette['muted']))
            painter.drawText(QRectF(x, height+14, width, 22), Qt.AlignCenter, months[i])
            if value:
                painter.drawText(QRectF(x, max(0, height-h-8), width, 16), Qt.AlignCenter, str(value))
        painter.end()


class ReadingInsights(QWidget):
    """In-window reading statistics; retains the selected reporting period."""
    def __init__(self, parent):
        super().__init__(parent)
        self.app = parent
        self.setObjectName('canvas')
        self._localized = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 14)
        outer.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(self.localized_label('Okuma istatistikleri', 'Reading insights', 'heading'), 1)
        outer.addLayout(header)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.year = QSpinBox()
        self.year.setObjectName('plainSpin')
        self.year.setRange(1900, date.today().year)
        self.year.setValue(date.today().year)
        self.year.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.year.setFixedWidth(95)
        self.year.setFixedHeight(36)
        self.year.setKeyboardTracking(False)
        self.month = combo([])
        self.month.setFixedHeight(36)
        self.month.setMinimumWidth(160)
        row.addWidget(self.localized_label('Yıl', 'Year', 'muted'))
        row.addWidget(self.year)
        row.addSpacing(8)
        row.addWidget(self.localized_label('Dönem', 'Period', 'muted'))
        row.addWidget(self.month)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addWidget(divider())
        self.scroll = QScrollArea()
        body = QWidget()
        themed_scroll(self.scroll, body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 6, 10, 6)
        layout.setSpacing(12)
        metrics = QHBoxLayout()
        metrics.setSpacing(20)
        self.metrics = []
        for tr, en in [('Tamamlanan okuma', 'Completed readings'), ('Net sayfa ilerlemesi', 'Net pages logged'), ('Ortalama puan', 'Average rating')]:
            col = QVBoxLayout()
            col.setSpacing(5)
            col.addWidget(self.localized_label(tr, en, 'muted', True))
            value = label('—', 'detailTitle')
            self.metrics.append(value)
            col.addWidget(value)
            metrics.addLayout(col, 1)
        layout.addLayout(metrics)
        layout.addWidget(divider())
        layout.addWidget(self.localized_label('Yıllık okuma dağılımı', 'Reading activity by month', 'section'))
        self.chart = MonthlyChart(parent.theme)
        layout.addWidget(self.chart)
        self.chart_summary = label('', 'muted', True)
        layout.addWidget(self.chart_summary)
        layout.addWidget(divider())
        layout.addWidget(self.localized_label('Okuma hedefi', 'Reading goal', 'section'))
        goal_row = QHBoxLayout()
        self.goal = QSpinBox()
        self.goal.setObjectName('plainSpin')
        self.goal.setRange(0, 100000)
        self.goal.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.goal.setMinimumHeight(36)
        self.goal.setKeyboardTracking(False)
        goal_row.addWidget(self.goal, 1)
        self.goal_save = button('', self.save_goal, 'primary')
        self.goal_save.setMinimumHeight(36)
        goal_row.addWidget(self.goal_save)
        goal_row.addStretch(1)
        layout.addLayout(goal_row)
        self.goal_bar = progress_bar()
        layout.addWidget(self.goal_bar)
        self.goal_caption = label('', 'muted')
        layout.addWidget(self.goal_caption)
        layout.addWidget(divider())
        rankings = QHBoxLayout()
        rankings.setSpacing(24)
        for attr, tr, en in [('categories', 'En çok okunan kategoriler', 'Top categories'), ('authors', 'En çok okunan yazarlar', 'Top authors')]:
            col = QVBoxLayout()
            col.setSpacing(6)
            col.addWidget(self.localized_label(tr, en, 'section', True))
            value = label('', '', True)
            setattr(self, attr, value)
            col.addWidget(value)
            col.addStretch(1)
            rankings.addLayout(col, 1)
        layout.addLayout(rankings)
        layout.addWidget(self.localized_label('Yalnızca tarihli tamamlamalar ve kaydedilen net sayfa değişimleri sayılır. Yeniden okumalar ayrı kayıttır. Silinen kitaplar geri yüklenene kadar dahil edilmez.',
                                  'Only dated completions and logged net page changes count. Rereads count separately. Deleted books are excluded until restored.', 'muted', True))
        layout.addStretch(1)
        outer.addWidget(self.scroll, 1)
        self.update_preferences()
        self.year.valueChanged.connect(self.refresh)
        self.month.currentIndexChanged.connect(self.refresh)

    def localized_label(self, tr, en, role='', wrap=False):
        widget = label(tx(tr, en), role, wrap)
        self._localized.append((widget, tr, en))
        return widget

    def update_preferences(self):
        for widget, tr, en in self._localized:
            widget.setText(tx(tr, en))
        self.year.setAccessibleName(tx('Yıl', 'Year'))
        self.month.setAccessibleName(tx('Dönem', 'Period'))
        self.goal.setAccessibleName(tx('Kitap hedefi (0: hedef yok)', 'Book goal (0: no goal)'))
        self.goal.setSpecialValueText(tx('Hedef yok', 'No goal'))
        self.goal_save.setText(tx('Hedefi kaydet', 'Save goal'))
        selected_month = self.month.currentData() or 0
        names = tx('Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık',
                   'January February March April May June July August September October November December').split()
        self.month.blockSignals(True)
        try:
            self.month.clear()
            self.month.addItem(tx('Tüm yıl', 'Full year'), 0)
            for i, name in enumerate(names, 1):
                self.month.addItem(name, i)
            self.month.setCurrentIndex(self.month.findData(selected_month))
        finally:
            self.month.blockSignals(False)
        self.chart.theme = self.app.theme
        self.refresh()

    def period(self):
        month = self.month.currentData()
        return str(self.year.value()) + (f'-{month:02d}' if month else '')

    def save_goal(self):
        self.goal.interpretText()
        if self.app.operation(lambda: self.app.db.save_reading_goal(self.period(), self.goal.value())):
            self.refresh()

    def refresh(self, *_):
        stats = insights(self.app.db.get_all_books(), self.year.value(), self.month.currentData())
        for widget, value in zip(self.metrics, (stats['completed'], stats['pages'], f"{stats['average_rating']:.1f}/5" if stats['average_rating'] is not None else '—')):
            widget.setText(str(value))
        self.chart.values = stats['monthly']
        self.chart.update()
        self.chart_summary.setText(tx('Yıl toplamı: ', 'Year total: ') + str(sum(stats['monthly'])))
        target = self.app.db.get_reading_goals().get(self.period(), 0)
        self.goal.setValue(target)
        self.goal_bar.setVisible(bool(target))
        self.goal_bar.setValue(min(100, round(stats['completed']*100/target)) if target else 0)
        self.goal_caption.setText(f"{stats['completed']} / {target}" if target else tx('İsteğe bağlı hedef belirle.', 'Set an optional goal.'))
        for widget, values in ((self.categories, stats['categories']), (self.authors, stats['authors'])):
            widget.setText('\n'.join(f'{name} · {count}' for name, count in values) or tx('Henüz veri yok.', 'No data yet.'))


class CardPreferences(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.app = parent
        self.setWindowTitle(tx('Kart görünümü', 'Card appearance'))
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.addWidget(label(tx('Kart görünümü', 'Card appearance'), 'dialogTitle'))
        form = QFormLayout()
        self.size = combo([(tx('Küçük', 'Small'), 'small'), (tx('Orta', 'Medium'), 'medium'), (tx('Büyük', 'Large'), 'large')])
        self.mode = combo([(tx('Minimal', 'Minimal'), 'minimal'), (tx('Standart', 'Standard'), 'standard'), (tx('Detaylı', 'Detailed'), 'detailed')])
        set_combo(self.size, parent.card_size)
        set_combo(self.mode, parent.card_mode)
        form.addRow(tx('Kart boyutu', 'Card size'), self.size)
        form.addRow(tx('Bilgi düzeyi', 'Information density'), self.mode)
        layout.addLayout(form)
        layout.addWidget(label(tx('Minimal: kapak ve işlemler. Standart: mevcut kart. Detaylı: okuma ilerlemesi ve format bilgisi.',
                                  'Minimal: cover and actions. Standard: current card. Detailed: progress and format.'), 'muted', True))
        layout.addLayout(dialog_footer(tx('İptal', 'Cancel'), self.reject, tx('Uygula', 'Apply'), self.save))

    def save(self):
        self.app.set_card_preferences(self.size.currentData(), self.mode.currentData())
        self.accept()

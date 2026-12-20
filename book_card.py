"""Cover rendering and responsive library cards."""
from tooltip_security import safe_tooltip
from pathlib import Path
import hashlib
import stat as stat_module
from PySide6.QtCore import Qt, QSize, QRectF, QVariantAnimation, QEasingCurve, QSignalBlocker
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPainterPath, QPixmapCache
from PySide6.QtWidgets import QCheckBox, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGraphicsDropShadowEffect
from assets_manager import ACCENT_COLOR
from theme import PALETTES
from modern_ui import tx, text, button, label, with_icon, ui_icon
from library_features import rating_of
from cover_security import local_cover_path, validate_raster, MAX_LEGACY_COVER_BYTES
from rating_stars import star_strip, rating_caption
from reading_features import progress_of, reading_of
from reading_ui import format_caption, progress_bar

CARD_WIDTH = 180
GRID_GAP = 4
STATUS_COLORS = {
    "Light": {"read": "#26734C", "in_progress": "#94641E", "unread": ACCENT_COLOR},
    "Dark": {"read": "#A7E5C6", "in_progress": "#F0CA89", "unread": "#D7CBFA"},
}


def cover_revision(book):
    path = book.get('cover') or ''
    try:
        stat = local_cover_path(path).stat() if path and path != 'default' else None
    except (OSError, ValueError, TypeError):
        stat = None
    return (path, stat.st_mtime_ns if stat else None, stat.st_size if stat else None,
            stat.st_ctime_ns if stat else None, bool(stat and stat_module.S_ISREG(stat.st_mode)))


def cover_pixmap(book, size, theme, *, revision=None):
    """Cache decoded real covers by file revision; placeholders by metadata."""
    revision = cover_revision(book) if revision is None else revision
    path = revision[0]
    fingerprint = (*revision, size.width(), size.height())
    image_key = 'shelfy-image-' + hashlib.sha256(repr(fingerprint).encode('utf-8')).hexdigest()
    key = 'shelfy-cover-' + hashlib.sha256(repr((*fingerprint, theme, book.get('title'), book.get('author'))).encode('utf-8')).hexdigest()
    cached = QPixmap()
    if revision[-1] and QPixmapCache.find(image_key, cached) and not cached.isNull():
        return cached
    if QPixmapCache.find(key, cached) and not cached.isNull():
        return cached
    target = QPixmap(size)
    target.fill(Qt.transparent)
    image = None
    if revision[-1]:
        try:
            _, image = validate_raster(path, limit=MAX_LEGACY_COVER_BYTES, target_size=size)
        except (OSError, ValueError, TypeError):
            pass  # Retain the original file, show the standard placeholder.
    painter = QPainter(target)
    painter.setRenderHint(QPainter.Antialiasing)
    w, h = size.width(), size.height()
    if image is not None and not image.isNull():
        pm = QPixmap.fromImage(image).scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x, y = (w-pm.width()) // 2, (h-pm.height()) // 2
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(x, y, pm.width(), pm.height()), 3, 3)
        painter.setClipPath(clip)
        painter.drawPixmap(x, y, pm)
    else:
        title = str(book.get('title') or 'Shelfy')
        author = str(book.get('author') or '')
        colors = [('#4E148C', '#F6EDFF'), ('#613DC1', '#FFFFFF'), ('#34365C', '#F2F2FF'), ('#DCDCF5', '#30264F'), ('#DCEEF8', '#283F55')]
        bg, fg = colors[hashlib.sha256(title.encode('utf-8')).digest()[0] % len(colors)]
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(QRectF(0, 0, w, h), 4, 4)
        painter.setBrush(QColor(0, 0, 0, 35))
        painter.drawRect(QRectF(0, 4, max(2, w*.045), h-8))
        painter.setPen(QPen(QColor(fg), max(0.6, w/170)))
        inset = max(4, w*.10)
        painter.drawRoundedRect(QRectF(inset, inset, w-2*inset, h-2*inset), 2, 2)
        if w >= 70:
            font = QFont('Georgia')
            font.setPixelSize(max(11, int(w*.13)))
            font.setBold(True)
            painter.setFont(font)
            fm = painter.fontMetrics()
            content_w = int(w-2*inset-10)
            # Bound long titles to a compact block; full title remains on card.
            words = title.split()
            lines = []
            line = ''
            while words and len(lines) < 4:
                trial = (line+' '+words[0]).strip()
                if fm.horizontalAdvance(trial) <= content_w:
                    line = trial
                    words.pop(0)
                elif line:
                    lines.append(line)
                    line = ''
                else:
                    lines.append(fm.elidedText(words.pop(0), Qt.ElideRight, content_w))
            if line and len(lines) < 4:
                lines.append(line)
            if words and lines:
                lines[-1] = fm.elidedText(lines[-1]+'…', Qt.ElideRight, content_w)
            align = Qt.AlignmentFlag.AlignHCenter.value | Qt.AlignmentFlag.AlignVCenter.value
            painter.drawText(QRectF(inset+5, h*.23, content_w, h*.48), align, '\n'.join(lines))
            font = QFont('Segoe UI')
            font.setPixelSize(max(8, int(w*.075)))
            painter.setFont(font)
            painter.drawText(
                QRectF(inset+5, h*.76, content_w, h*.13),
                align,
                painter.fontMetrics().elidedText(author, Qt.ElideRight, content_w)
            )
            painter.drawLine(int(w*.38), int(h*.17), int(w*.62), int(h*.17))
    painter.end()
    QPixmapCache.insert(image_key if image is not None and not image.isNull() else key, target)
    return target


def card_rows(books):
    """Only reserve optional rows that are used on this page of cards."""
    rating = fmt = progress = False
    for book in books:
        rating |= rating_of(book) > 0
        fmt |= reading_of(book)['format'] != 'unspecified'
        page, total, _ = progress_of(book)
        progress |= bool(page or total or book.get('reading_status') == 'read')
    return rating, fmt, progress


class BookCard(QWidget):
    """Responsive cover-first card; fixed slot keeps neighbours stable on hover."""
    def __init__(self, book, theme, open_book, quick_menu=None, parent=None, selection_callback=None, selected=False, mode="standard", animations=True, series_context=False, reserved_rows=None, initial_width=CARD_WIDTH):
        super().__init__(parent)
        self.book = book
        self.series_context = series_context
        self.mode = mode
        self.reserved_rows = reserved_rows if reserved_rows is not None else card_rows([book])
        self.animations = animations
        self.selection_callback = selection_callback
        self.theme = theme
        self.setObjectName('cardSlot')
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.card = QFrame(self)
        self.card.setObjectName('bookCard')
        self.card.move(8, 8)
        self._hovered = False
        self._lift_amount = 0.0
        self._width = 0
        self._cover_state = None
        self._effect = QGraphicsDropShadowEffect(self.card)
        self._effect.setOffset(0, 1)
        self._effect.setBlurRadius(12)
        self._effect.setEnabled(False)
        self.card.setGraphicsEffect(self._effect)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._lift)
        self._anim.finished.connect(self._settle)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(10, 10, 10, 9)
        lay.setSpacing(4)
        self.card_layout = lay
        self.cover = button(
            '',
            lambda: self.open_or_select(open_book, self.book),
            'coverButton',
            tx('Kitabı seç', 'Select book') if selection_callback is not None else tx('Kitap detaylarını aç', 'Open book details')
        )
        lay.addWidget(self.cover)
        self.title = button('', lambda: self.open_or_select(open_book, self.book), 'bookTitleButton', book.get('title') or text('no_title'))
        lay.addWidget(self.title)
        self.author = label('', 'muted')
        self.author.setToolTip(safe_tooltip(book.get('author', '')))
        lay.addWidget(self.author)
        self.rating_label = label('', 'cardRating')
        # Attach before setVisible(): a parentless label would become a window.
        lay.addWidget(self.rating_label)
        self.update_rating()
        self.progress_caption = label('', 'muted')
        self.progress_bar = progress_bar()
        self.format_label = label('', 'muted')
        lay.addWidget(self.format_label)
        lay.addWidget(self.progress_caption)
        lay.addWidget(self.progress_bar)
        self.update_reading_display()
        # Reserve only optional rows present somewhere on this page. Retain
        # their size at their natural position, not as a large footer gap.
        self._reserve_optional_rows()
        row = QHBoxLayout()
        row.setSpacing(3)
        status = book.get('reading_status', 'unread')
        colors = STATUS_COLORS[theme]
        tag = label('●  '+text(status if status in colors else 'unread'), 'readingStatus')
        self.status_tag = tag
        self.more = None
        tag.setStyleSheet(f'color:{colors.get(status,colors["unread"])}; background:transparent; font-size:11px;')
        row.addWidget(tag)
        row.addStretch()
        if selection_callback is not None:
            self.select_check = QCheckBox()
            self.select_check.setStyleSheet("QCheckBox { padding: 0; }")
            self.select_check.setFixedHeight(24)
            self.select_check.setAccessibleName(tx('Kitabı seç', 'Select book'))
            self.select_check.setChecked(selected)
            self.select_check.toggled.connect(lambda checked: selection_callback(self.book['id'], checked))
            row.addWidget(self.select_check)
        if quick_menu and selection_callback is None:
            more = with_icon(
                button('', role='bookMenuButton', tip=tx('Kitap işlemleri', 'Book actions')),
                'more',
                theme,
                size=17
            )
            self.more = more
            more.setFixedSize(28, 24)
            more.clicked.connect(lambda: quick_menu(self.book, more))
            row.addWidget(more)
        if mode != 'minimal' or quick_menu or selection_callback is not None:
            lay.addSpacing(4)
        lay.addLayout(row)
        if self.mode == 'minimal':
            self.title.hide()
            self.author.hide()
            self.status_tag.hide()
        self.cover.setAccessibleName(str(book.get('title') or text('no_title')))
        self.set_card_width(initial_width)

    def _reserve_optional_rows(self):
        rating, fmt, progress = self.reserved_rows
        for widget, reserve in (
            (self.rating_label, rating and self.mode != 'minimal'),
            (self.format_label, fmt and self.mode == 'detailed'),
            (self.progress_caption, progress and self.mode == 'detailed'),
            (self.progress_bar, progress and self.mode == 'detailed'),
        ):
            policy = widget.sizePolicy()
            policy.setRetainSizeWhenHidden(bool(reserve))
            widget.setSizePolicy(policy)

    def bind_book(self, book, reserved_rows, selected=False):
        """Reuse a slot without reconnecting signals or retaining old book IDs.

        The caller recreates the slot when its structural preferences change.
        """
        changed = self.book != book
        previous_status = self.book.get('reading_status', 'unread')
        rating_changed = rating_of(self.book) != rating_of(book)
        reading_changed = (self.book.get('reading') != book.get('reading') or
                           previous_status != book.get('reading_status', 'unread'))
        rows_changed = self.reserved_rows != reserved_rows
        if self.book.get('id') != book.get('id'):
            # A press/drag/focus from the previous record must not act on the next.
            for widget in (self.cover, self.title, self.more, getattr(self, 'select_check', None)):
                if widget is not None:
                    widget.setDown(False)
                    widget.clearFocus()
            if hasattr(self, '_drag_filter'):
                self._drag_filter.origin = None
            if self._hovered or self._lift_amount or self._effect.isEnabled():
                self._anim.stop()
                self._hovered = False
                self._lift(0.0)
                self._effect.setEnabled(False)
                self.card.setStyleSheet('')
        self.book = book
        if self.selection_callback is not None:
            with QSignalBlocker(self.select_check):
                self.select_check.setChecked(selected)
        if changed:
            self.author.setToolTip(safe_tooltip(str(book.get('author') or '')))
            self.cover.setAccessibleName(str(book.get('title') or text('no_title')))
            if rating_changed:
                self.update_rating()
            if reading_changed:
                self.update_reading_display()
            status = book.get('reading_status', 'unread')
            colors = STATUS_COLORS[self.theme]
            status = status if status in colors else 'unread'
            if status != previous_status:
                self.status_tag.setText('●  '+text(status))
                self.status_tag.setStyleSheet(f'color:{colors[status]}; background:transparent; font-size:11px;')
        if rows_changed:
            self.reserved_rows = reserved_rows
            self._reserve_optional_rows()
        # Check file revisions even when metadata is unchanged (external cover edit).
        self._update_cover()
        if changed:
            self._fit_title_author()
        if changed or rows_changed:
            self._fit_height()

    def park(self):
        self.hide()
        if hasattr(self, '_drag_filter'):
            self._drag_filter.origin = None
        for widget in (self.cover, self.title, self.more, getattr(self, 'select_check', None)):
            if widget is not None:
                widget.setDown(False)
                widget.clearFocus()
        if self._hovered or self._lift_amount or self._effect.isEnabled():
            self._anim.stop()
            self._hovered = False
            self._lift(0.0)
            self._effect.setEnabled(False)
            self.card.setStyleSheet('')

    def open_or_select(self, callback, book):
        if self.selection_callback is not None:
            self.select_check.toggle()
        else:
            callback(book)

    def update_rating(self):
        value = rating_of(self.book)
        self.rating_label.setVisible(value > 0 and self.mode != "minimal")
        self.rating_label.setToolTip(safe_tooltip(rating_caption(value)))
        self.rating_label.setAccessibleName(rating_caption(value))
        if value:
            self.rating_label.setPixmap(star_strip(value, self.theme, size=13))
        else:
            self.rating_label.clear()

    def update_reading_display(self):
        page, total, percent = progress_of(self.book)
        fmt = reading_of(self.book)['format']
        detailed = self.mode == 'detailed'
        self.format_label.setText(format_caption(fmt))
        self.format_label.setVisible(detailed and fmt != 'unspecified')
        completed = self.book.get('reading_status') == 'read'
        self.progress_caption.setText(f'{page}/{total} · {percent}%' if total else f'{percent}%' if completed else f'{page} {tx("sayfa", "pages")}')
        self.progress_caption.setVisible(detailed and bool(page or total or completed))
        self.progress_bar.setValue(percent or 0)
        self.progress_bar.setVisible(detailed and percent is not None)

    def update_preferences(self, theme):
        self.theme = theme
        self.update_rating()
        self.update_reading_display()
        self._anim.stop()
        self._hovered = False
        self._lift(0.0)
        self._effect.setEnabled(False)
        self.card.setStyleSheet('')
        status = self.book.get('reading_status', 'unread')
        colors = STATUS_COLORS[theme]
        if status not in colors:
            status = 'unread'
        self.status_tag.setText('●  '+text(status))
        self.status_tag.setStyleSheet(f'color:{colors[status]}; background:transparent; font-size:11px;')
        tip = tx('Kitabı seç', 'Select book') if self.selection_callback is not None else tx('Kitap detaylarını aç', 'Open book details')
        if self.selection_callback is not None:
            self.select_check.setAccessibleName(tip)
        self.cover.setToolTip(safe_tooltip(tip))
        self.cover.setAccessibleName(f"{self.book.get('title') or text('no_title')} · {tip}")
        if self.more is not None:
            self.more.setIcon(ui_icon('more', theme))
            tip = tx('Kitap işlemleri', 'Book actions')
            self.more.setToolTip(safe_tooltip(tip))
            self.more.setAccessibleName(tip)
        width = self._width or CARD_WIDTH
        self._width = 0
        self.set_card_width(width)

    def set_card_width(self, width):
        if width == self._width:
            return
        self._width = width
        cover_w = width-22
        cover_h = round(cover_w*1.32)
        # Resolve the actual styled font metrics before sizing text rows.
        # A fixed 14px label can be shorter than the font on some platforms.
        self.card.ensurePolished()
        for widget in (self.title, self.author, self.rating_label,
                       self.format_label, self.progress_caption, self.status_tag):
            widget.ensurePolished()
        title_metrics = self.title.fontMetrics()
        self.title.setFixedHeight(title_metrics.height() + title_metrics.lineSpacing() + 4)
        for widget in (self.author, self.format_label, self.progress_caption):
            widget.setFixedHeight(widget.fontMetrics().height() + 3)
        self.rating_label.setFixedHeight(max(15, self.rating_label.fontMetrics().height() + 2))
        footer_height = max(24, self.status_tag.fontMetrics().height() + 4)
        self.status_tag.setFixedHeight(footer_height)
        if self.more is not None:
            self.more.setFixedHeight(footer_height)
        if self.selection_callback is not None:
            self.select_check.setFixedHeight(footer_height)
        size = QSize(cover_w, cover_h)
        self.cover.setIconSize(size)
        self.cover.setFixedHeight(cover_h+2)
        self._update_cover()
        self._fit_title_author()
        self._fit_height()

    def _update_cover(self):
        size = self.cover.iconSize()
        revision = cover_revision(self.book)
        state = (revision, size.width(), size.height(), self.theme,
                 self.book.get('title'), self.book.get('author'))
        if state != self._cover_state:
            self.cover.setIcon(QIcon(cover_pixmap(self.book, size, self.theme, revision=revision)))
            self._cover_state = state

    def _fit_title_author(self):
        width = self._width
        full = str(self.book.get('title') or text('no_title'))
        if self.series_context:
            from organization import series_number
            if series_number(self.book):
                full = f'#{series_number(self.book)} · {full}'
        self.title.setToolTip(safe_tooltip(full))
        self.title.setAccessibleName(full)
        self.title.ensurePolished()
        fm = self.title.fontMetrics()
        limit = width-26
        words = full.split()
        first = ''
        while words and fm.horizontalAdvance((first+' '+words[0]).strip()) <= limit:
            first = (first+' '+words.pop(0)).strip()
        if not first and words:
            first = fm.elidedText(words.pop(0), Qt.ElideRight, limit)
        second = fm.elidedText(' '.join(words), Qt.ElideRight, limit)
        self.title.setText(first+('\n'+second if second else ''))
        self.author.setText(self.author.fontMetrics().elidedText(
            str(self.book.get('author') or text('unknown')),
            Qt.ElideRight,
            limit
        ))
    def _fit_height(self):
        width = self._width
        # Derive the height from the actual layout, including optional rows,
        # spacing and margins. No expanding spacer between content and footer.
        self.card_layout.invalidate()
        margins = self.card.contentsMargins()
        height = self.card_layout.sizeHint().height() + margins.top() + margins.bottom()
        self.card.setFixedSize(width, height)
        self.setFixedSize(width+16, height+16)
        self.card_layout.activate()

    def _lift(self, value):
        self._lift_amount = float(value)
        self.card.move(8, 8-round(self._lift_amount))
        color = QColor(PALETTES[self.theme]['glow'])
        color.setAlpha(round(145*self._lift_amount/5))
        self._effect.setColor(color)
        self._effect.setBlurRadius(8+self._lift_amount*1.2)

    def _settle(self):
        if not self._hovered:
            self._effect.setEnabled(False)

    def _hover(self, active):
        if active == self._hovered:
            return
        self._hovered = active
        p = PALETTES[self.theme]
        self.card.setStyleSheet(f'QFrame#bookCard {{ background:{p["card"]}; border:1px solid {p["glow"] if active else p["cardedge"]}; border-radius:12px; }}')
        if active:
            self._effect.setEnabled(True)
        self._anim.stop()
        if not self.animations:
            self._lift(0.0)
            self._effect.setEnabled(False)
            return
        self._anim.setStartValue(self._lift_amount)
        self._anim.setEndValue(5.0 if active else 0.0)
        self._anim.start()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._hover(True)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._hover(False)

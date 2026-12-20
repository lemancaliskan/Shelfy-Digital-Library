"""Theme-aware vector stars for book cards and the interactive rating editor."""
from math import cos, pi, sin

from PySide6.QtCore import QEvent, QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QWidget

from modern_ui import txf, button, label, tx
from theme import PALETTES


def star_strip(value, theme, size=14, count=5, gap=2, preview=False):
    """Draw crisp stars without relying on a platform-specific symbol font."""
    width = count * size + (count - 1) * gap
    pixmap = QPixmap(width * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.transparent)
    palette = PALETTES[theme]
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    for i in range(count):
        path = QPainterPath()
        for vertex in range(10):
            angle = vertex * pi / 5 - pi / 2
            radius = size * (0.42 if vertex % 2 == 0 else 0.19)
            point = QPointF(i * (size + gap) + size / 2 + radius * cos(angle),
                            size / 2 + radius * sin(angle))
            if vertex == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        path.closeSubpath()
        filled = i < value
        color = QColor(palette['accent'] if filled else palette['muted'])
        painter.setPen(QPen(color, 1.05, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if filled:
            fill = QColor(color)
            if preview:
                fill.setAlpha(160)
            painter.setBrush(fill)
        else:
            painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)
    painter.end()
    return pixmap


def rating_caption(value):
    return txf('Puan: {0}/5', 'Rating: {0}/5', value) if value else tx('Puanlanmadı', 'Not rated')


class StarRating(QWidget):
    """Click or keyboard-select a rating; hovering never changes saved data."""
    def __init__(self, value, theme, parent=None):
        super().__init__(parent)
        self._value = value
        self._theme = theme
        self._preview = None
        self.stars = []
        self.setAccessibleName(tx('Puanım', 'My rating'))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        for number in range(1, 6):
            star = button('', lambda checked=False, n=number: self.set_value(n),
                          'ratingStar', tx('1 yıldız', '1 star') if number == 1 else txf('{0} yıldız', '{0} stars', number))
            star.setCheckable(True)
            star.setAutoDefault(False)
            star.setFixedSize(30, 32)
            star.setIconSize(QSize(22, 22))
            star.installEventFilter(self)
            self.stars.append(star)
            layout.addWidget(star)
        layout.addSpacing(8)
        self.caption = label('', 'muted')
        layout.addWidget(self.caption)
        self.clear = button(tx('Temizle', 'Clear'), lambda: self.set_value(0), 'quiet')
        self.clear.setAutoDefault(False)
        layout.addWidget(self.clear)
        layout.addStretch(1)
        self._render()

    def value(self):
        return self._value

    def set_value(self, value):
        if not 0 <= value <= 5:
            raise ValueError('Rating must be between 0 and 5.')
        self._value = value
        self._preview = None
        self._render()

    def eventFilter(self, watched, event):
        if watched in self.stars:
            if event.type() == QEvent.Type.Enter:
                self._preview = self.stars.index(watched) + 1
                self._render()
            elif event.type() == QEvent.Type.Leave:
                self._preview = None
                self._render()
        return super().eventFilter(watched, event)

    def _render(self):
        shown = self._value if self._preview is None else self._preview
        for i, star in enumerate(self.stars):
            star.setChecked(i < self._value)
            star.setIcon(QIcon(star_strip(int(i < shown), self._theme, size=22,
                                          count=1, preview=self._preview is not None)))
        self.caption.setText(f'{shown}/5' if shown else tx('Puanlanmadı', 'Not rated'))
        self.clear.setEnabled(bool(self._value))

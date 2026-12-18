"""Regression coverage for compact card geometry on real Qt platforms."""
import importlib.util
import os
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 is not installed')
class BookCardLayoutTests(TestCase):
    def test_text_rows_and_footer_do_not_overlap_or_leave_large_gap(self):
        with mock.patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            from PySide6.QtWidgets import QApplication, QWidget, QHBoxLayout
            from book_card import BookCard, card_rows
            from theme import stylesheet

            app = QApplication.instance() or QApplication([])
            book = {'id': 'a', 'title': 'Sonsuza Dek Sen', 'author': 'Jojo Moyes',
                    'reading_status': 'unread',
                    'reading': {'format': 'ebook', 'total_pages': 545}}
            rated = dict(book, id='b', rating=5,
                         title='A much longer book title that must be limited to two lines')
            for theme in ('Light', 'Dark'):
                for mode in ('minimal', 'standard', 'detailed'):
                    with self.subTest(theme=theme, mode=mode):
                        parent = QWidget()
                        parent.setStyleSheet(stylesheet(theme))
                        layout = QHBoxLayout(parent)
                        slots = card_rows([book, rated])
                        cards = [BookCard(b, theme, lambda *_: None, lambda *_: None,
                                          parent=parent, mode=mode, reserved_rows=slots)
                                 for b in (book, rated)]
                        for card in cards:
                            layout.addWidget(card)
                        try:
                            parent.show()
                            for width in (140, 160, 180, 220):
                                for card in cards:
                                    card.set_card_width(width)
                                app.processEvents()
                                self.assertEqual(cards[0].height(), cards[1].height())
                                for card in cards:
                                    visible = [w for w in (card.cover, card.title, card.author,
                                                card.rating_label, card.format_label,
                                                card.progress_caption, card.progress_bar,
                                                card.status_tag if mode != 'minimal' else card.more)
                                               if not w.isHidden()]
                                    for first, second in zip(visible, visible[1:]):
                                        self.assertLess(first.geometry().bottom(), second.geometry().top())
                                    for w in (card.author, card.format_label, card.progress_caption):
                                        if not w.isHidden():
                                            self.assertGreaterEqual(w.height(), w.fontMetrics().height())
                                    if mode != 'minimal':
                                        fm = card.title.fontMetrics()
                                        self.assertLessEqual(len(card.title.text().splitlines()), 2)
                                        self.assertGreaterEqual(card.title.height(), fm.height() + fm.lineSpacing())
                                    if mode == 'detailed':
                                        gap = card.status_tag.geometry().top() - card.progress_bar.geometry().bottom() - 1
                                        self.assertLessEqual(gap, 14)
                                    bottom = card.card.contentsRect().bottom() - visible[-1].geometry().bottom()
                                    self.assertLessEqual(bottom, 12)
                        finally:
                            parent.close()
                            parent.deleteLater()
                            app.processEvents()

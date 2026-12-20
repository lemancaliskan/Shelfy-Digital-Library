"""Regression checks for bounded card reuse and unchanged record actions."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless


@skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 unavailable')
class GuiReuseTests(TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QApplication
        from translations import get_language, set_language
        self.qt = QApplication.instance() or QApplication([])
        old = get_language()
        self.addCleanup(set_language, old)

    def test_rebind_updates_display_and_callbacks(self):
        from PySide6.QtWidgets import QWidget, QHBoxLayout
        from book_card import BookCard, card_rows
        from theme import stylesheet
        old = {'id':'old', 'title':'Old title', 'author':'Old author', 'reading_status':'unread'}
        new = {'id':'new', 'title':'New title', 'author':'New author', 'reading_status':'read',
               'rating':5, 'reading':{'format':'ebook', 'total_pages':120, 'sessions':[]}}
        parent = QWidget(); parent.setStyleSheet(stylesheet('Light'))
        layout = QHBoxLayout(parent)
        opened = mock.Mock(); menu = mock.Mock()
        card = BookCard(old, 'Light', opened, menu, parent=parent, mode='detailed', animations=False, initial_width=180)
        fresh = BookCard(new, 'Light', opened, menu, parent=parent, mode='detailed', animations=False, initial_width=180)
        layout.addWidget(card); layout.addWidget(fresh)
        try:
            parent.show(); self.qt.processEvents()
            card.bind_book(new, card_rows([new])); self.qt.processEvents()
            self.assertEqual(card.book['id'], 'new')
            self.assertEqual(card.title.text(), fresh.title.text())
            self.assertEqual(card.title.toolTip(), fresh.title.toolTip())
            self.assertEqual(card.author.text(), fresh.author.text())
            self.assertEqual(card.status_tag.text(), fresh.status_tag.text())
            self.assertEqual(card.progress_bar.value(), 100)
            self.assertFalse(card.rating_label.isHidden())
            self.assertEqual(card.height(), fresh.height())
            for attr in ('cover','title','author','rating_label','format_label','progress_caption','progress_bar','status_tag','more'):
                actual, expected = getattr(card,attr), getattr(fresh,attr)
                self.assertEqual(actual.isHidden(), expected.isHidden(), attr)
                self.assertEqual(actual.geometry(), expected.geometry(), attr)
            card.cover.click(); card.title.click(); card.more.click()
            self.assertEqual(opened.call_args_list, [mock.call(new), mock.call(new)])
            menu.assert_called_once_with(new, card.more)
            card.bind_book(old, card_rows([old])); self.qt.processEvents()
            self.assertTrue(card.rating_label.isHidden())
            self.assertTrue(card.progress_bar.isHidden())
            self.assertLess(card.height(), fresh.height())
            card.cover.click(); opened.assert_called_with(old)
        finally:
            parent.close(); parent.deleteLater(); self.qt.processEvents()

    def test_selection_rebind_does_not_emit_stale_id(self):
        from book_card import BookCard
        from PySide6.QtWidgets import QWidget
        parent = QWidget()
        changed = mock.Mock(); opened = mock.Mock()
        card = BookCard({'id':'a','title':'A'}, 'Light', opened, parent=parent, selection_callback=changed)
        try:
            card.bind_book({'id':'b','title':'B'}, (False,False,False), selected=True)
            changed.assert_not_called()
            self.assertTrue(card.select_check.isChecked())
            card.cover.click(); changed.assert_called_once_with('b', False)
            opened.assert_not_called()
            card.bind_book({'id':'c','title':'C'}, (False,False,False), selected=False)
            card.select_check.click(); self.assertEqual(changed.call_args, mock.call('c', True))
        finally:
            parent.deleteLater(); self.qt.processEvents()

    def test_cover_cache_shares_real_images_but_not_placeholders(self):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QImage, QPixmapCache
        from book_card import cover_pixmap, BookCard
        from PySide6.QtWidgets import QWidget
        QPixmapCache.clear()
        with TemporaryDirectory() as folder:
            path = Path(folder)/'cover.png'
            img = QImage(80,120,QImage.Format.Format_RGB32); img.fill(0xffff0000); self.assertTrue(img.save(str(path)))
            a = {'id':'a','title':'A','author':'First','cover':str(path)}
            b = dict(a,id='b',title='B',author='Second')
            size = QSize(80,120)
            first = cover_pixmap(a,size,'Light')
            second = cover_pixmap(b,size,'Dark')
            self.assertEqual(first.cacheKey(), second.cacheKey())
            self.assertEqual(first.toImage().pixelColor(40,60).name(), '#ff0000')
            missing_a = cover_pixmap(dict(a,cover='default'),size,'Light')
            missing_b = cover_pixmap(dict(b,cover='default'),size,'Light')
            self.assertNotEqual(missing_a.cacheKey(), missing_b.cacheKey())
            parent = QWidget(); card = BookCard(a,'Light',lambda *_:None,parent=parent)
            try:
                # Replace with different dimensions, making the file revision
                # different even on a filesystem with coarse timestamps.
                img = QImage(100,130,QImage.Format.Format_RGB32); img.fill(0xff00ff00)
                temp = path.with_name('new.png'); self.assertTrue(img.save(str(temp))); os.replace(temp,path)
                # Explicitly change timestamp for filesystems with unusual compression/size behavior.
                stat = path.stat(); os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns+2_000_000_000))
                card.bind_book(a,(False,False,False))
                icon = card.cover.icon().pixmap(card.cover.iconSize()).toImage()
                self.assertEqual(icon.pixelColor(icon.width()//2,icon.height()//2).name(), '#00ff00')
                self.assertNotEqual(cover_pixmap(a,size,'Light').cacheKey(), first.cacheKey())
            finally:
                parent.deleteLater(); self.qt.processEvents(); QPixmapCache.clear()

    def test_page_search_navigation_and_bounded_slots(self):
        from PySide6.QtCore import QSettings, QPoint, QCoreApplication, QEvent
        from shelfy_app import App, PAGE_SIZE
        from data_manager import JSONManager
        from benchmarks.phase2_fixture import seed
        with TemporaryDirectory() as folder, mock.patch('data_manager.get_base_path', return_value=folder), mock.patch('shelfy_app.get_base_path', return_value=folder):
            db = JSONManager(); seed(db, 100, 0)
            settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.Format.IniFormat)
            for key, value in {'automatic_backup':False,'theme':'Light','language':'TR','animations':False,'view':'grid','start_page':'library'}.items():
                settings.setValue(key,value)
            with mock.patch('shelfy_app.QSettings', return_value=settings), mock.patch.object(App,'open_book',autospec=True) as opened, mock.patch.object(App,'book_menu',autospec=True) as menu:
                w = App(db=db)
                def settle():
                    self.qt.processEvents(); w.resize_timer.stop(); w.reflow()
                    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete); self.qt.processEvents()
                def search(value):
                    w.search.setText(value); w.search_timer.stop(); w.refresh(); settle()
                def check_ids():
                    self.assertEqual([c.book['id'] for c in w.cards],[b['id'] for b in w.shown])
                    self.assertEqual(w.grid.count(),len(w.cards))
                    self.assertLessEqual(len(w._card_pool),PAGE_SIZE)
                    self.assertTrue(all(not c.isHidden() for c in w.cards))
                    self.assertTrue(all(c.isHidden() for c in w._card_pool[len(w.cards):]))
                try:
                    w.resize(1240,720); w.show(); settle(); check_ids()
                    slots = tuple(w.cards); self.assertEqual(len(slots),PAGE_SIZE)
                    w.refresh(); settle(); self.assertEqual(tuple(w.cards),slots)
                    slots[0]._drag_filter.origin = QPoint(2,2)
                    w.change_page(1); settle(); check_ids(); self.assertEqual(tuple(w.cards),slots)
                    self.assertIsNone(slots[0]._drag_filter.origin)
                    slots[0].cover.click(); self.assertEqual(opened.call_args.args[1]['id'],w.shown[0]['id'])
                    slots[0].title.customContextMenuRequested.emit(QPoint(2,2)); self.assertEqual(menu.call_args.args[1]['id'],w.shown[0]['id'])
                    for _ in range(3):
                        search('zznoresultzz'); self.assertFalse(w.cards); self.assertEqual(w.grid.count(),0)
                        self.assertTrue(all(c.isHidden() for c in slots))
                        search('unique-000099'); check_ids(); self.assertEqual(len(w.cards),1); self.assertIs(w.cards[0],slots[0])
                        search(''); check_ids(); self.assertEqual(tuple(w.cards),slots)
                    for view in ('table','shelf','grid'):
                        w.set_view(view); settle()
                        if view != 'grid': self.assertFalse(w.cards)
                    check_ids(); self.assertEqual(tuple(w.cards),slots)
                    w.toggle_selection(True); settle(); check_ids()
                    w.cards[0].select_check.click(); chosen = w.shown[0]['id']
                    self.assertEqual(w.selected_ids,{chosen})
                    w.change_page(1); settle(); check_ids()
                    self.assertFalse(w.cards[0].select_check.isChecked())
                    w.cards[0].select_check.click(); self.assertEqual(w.selected_ids,{chosen,w.shown[0]['id']})
                    w.change_page(-1); settle(); self.assertTrue(w.cards[0].select_check.isChecked())
                    w.finish_selection(); settle(); check_ids()
                    w.toggle_theme(); w.change_language('EN'); settle(); check_ids()
                    w.set_card_preferences('medium','detailed'); settle(); check_ids()
                    w.resize(1000,700); settle(); check_ids()
                    book_id=w.shown[0]['id']; db.update_book(book_id,{'title':'Changed test title','rating':5})
                    search('Changed test title'); check_ids(); self.assertEqual(w.cards[0].book['id'],book_id)
                    self.assertFalse(w.cards[0].rating_label.isHidden())
                    self.assertEqual(len(db.get_all_books()),100)
                finally:
                    w.close(); w.deleteLater(); QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete); self.qt.processEvents()

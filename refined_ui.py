"""Optional local journal and recovery tools; no network calls or file uploads."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QTextDocument, QFont, QTextCursor, QTextCharFormat
from pathlib import Path
from copy import deepcopy
from datetime import date
from PySide6.QtWidgets import QApplication, QFileDialog
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QLineEdit, QAbstractItemView, QWidget, QSplitter)
from modern_ui import txf, tx, text, label, button, combo, divider, confirm_delete, resize_dialog
from library_features import journal_entries, search_key
from library_tools import journal_rows, journal_text


class JournalDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(tx('Notlar ve alıntılar', 'Notes & quotes'))
        bounds=self.screen().availableGeometry()
        self.resize(min(850,bounds.width()-36),min(600,bounds.height()-48))
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        row = QHBoxLayout()
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(tx('Not, alıntı veya kitap ara…', 'Search notes, quotes or books…'))
        self.search.setClearButtonEnabled(True)
        row.addWidget(self.search, 1)
        self.kind = combo([(text('all'), ''), (tx('Notlar', 'Notes'), 'notes'), (tx('Alıntılar', 'Quotes'), 'quotes')])
        row.addWidget(self.kind)
        root.addLayout(row)
        controls=QHBoxLayout()
        self.flagged=combo([(tx('Tüm kayıtlar','All entries'),False),(tx('Favori / sabitlenen','Favorites / pinned'),True)])
        self.order=combo([(tx('En yeni','Newest'),True),(tx('En eski','Oldest'),False)])
        controls.addWidget(self.flagged); controls.addWidget(self.order); controls.addStretch()
        root.addLayout(controls)
        split = QSplitter(Qt.Horizontal,self)
        split.setChildrenCollapsible(False)
        self.list = QListWidget(split)
        self.list.setObjectName('journalResults')
        self.list.setAccessibleName(tx('Not ve alıntı listesi','Notes and quotes list'))
        self.list.setMinimumWidth(180)
        split.addWidget(self.list)
        panel=QWidget(split); detail=QVBoxLayout(panel); detail.setContentsMargins(10,0,0,0); detail.setSpacing(8)
        self.entry_title=label('', 'homeBookTitle',True); detail.addWidget(self.entry_title)
        self.entry_source=label('', 'muted',True); detail.addWidget(self.entry_source)
        self.preview = QPlainTextEdit(panel)
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName(tx('Seçili kayıt','Selected entry'))
        self.preview.setPlaceholderText(tx('Bir kayıt seç.', 'Select an entry.'))
        detail.addWidget(self.preview,1); split.addWidget(panel)
        split.setStretchFactor(0,2); split.setStretchFactor(1,3); root.addWidget(split,1)
        self.count = label('', 'muted')
        root.addWidget(self.count)
        root.addWidget(divider())
        row = QHBoxLayout()
        self.flag_btn=button(tx('Favori / sabitle','Favorite / pin'),self.toggle_flag)
        self.copy_btn=button(tx('Kopyala','Copy'),self.copy_entry)
        self.png_btn=button(tx('PNG kartı','PNG card'),self.png_card)
        self.export_btn=button(tx('Dışa aktar','Export'),self.export_entries)
        for b in (self.flag_btn,self.copy_btn,self.png_btn,self.export_btn):row.addWidget(b)
        root.addLayout(row)
        row=QHBoxLayout()
        row.addStretch()
        self.open_btn = button(tx('Kitapta düzenle', 'Edit in book'), self.open_entry, 'primary')
        row.addWidget(self.open_btn)
        row.addWidget(button(tx('Kapat', 'Close'), self.accept))
        root.addLayout(row)
        self.rows=[]
        self.search.textChanged.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.flagged.currentIndexChanged.connect(self.refresh)
        self.order.currentIndexChanged.connect(self.refresh)
        self.list.currentItemChanged.connect(self.show_entry)
        self.list.itemDoubleClicked.connect(lambda _: self.open_entry())
        self.refresh()

    def refresh(self, *_):
        self.books = {b['id']: b for b in self.app.db.get_books_for_display()}
        query = search_key(self.search.text())
        self.list.clear()
        self.rows = []
        for book, kind, index, entry in journal_rows(self.books.values(),self.kind.currentData(),self.flagged.currentData(),self.order.currentData()):
            value=str(entry.get('text') or '')
            haystack=search_key(' '.join(str(x or '') for x in (value,book.get('title'),book.get('author'))))
            if not all(term in haystack for term in query.split()):continue
            caption=tx('Not','Note') if kind=='notes' else tx('Alıntı','Quote')
            mark='★ ' if entry.get('favorite') else '↑ ' if entry.get('pinned') else ''
            snippet=' '.join(value.split()); page=entry.get('page'); stamp=entry.get('created_on')
            item=QListWidgetItem(mark+f'{book.get("title", "")} · {caption}'+(f' · {tx("Sayfa", "Page")} {page}' if page else '')+(f' · {stamp}' if stamp else '')+'\n'+snippet[:110]+('…' if len(snippet)>110 else ''))
            self.rows.append((book['id'],kind,index,value)); self.list.addItem(item)
        self.count.setText(txf('{0} kayıt', '{0} entries', len(self.rows)))
        if self.rows:
            self.list.setCurrentRow(0)
        self.show_entry()

    def show_entry(self, *_):
        index = self.list.currentRow()
        enabled = 0 <= index < len(getattr(self, 'rows', []))
        self.open_btn.setEnabled(enabled)
        self.copy_btn.setEnabled(enabled); self.flag_btn.setEnabled(enabled); self.export_btn.setEnabled(bool(self.rows))
        self.png_btn.setEnabled(enabled and self.rows[index][1]=='quotes')
        if enabled:
            book,kind,entry=self.selected_entry()
            flag=entry.get('favorite' if kind=='quotes' else 'pinned')
            self.entry_title.setText(str(book.get('title') or ''))
            self.entry_source.setText(' · '.join(str(v) for v in (book.get('author'),tx('Alıntı','Quote') if kind=='quotes' else tx('Not','Note'),txf('Sayfa {0}', 'Page {0}', entry['page']) if entry.get('page') else '',entry.get('created_on')) if v))
            self.flag_btn.setText(tx('Favoriden çıkar','Unfavorite') if flag and kind=='quotes' else tx('Sabitlemeyi kaldır','Unpin') if flag else tx('Favorile','Favorite') if kind=='quotes' else tx('Sabitle','Pin'))
        if not enabled:
            self.entry_title.clear(); self.entry_source.clear()
        self.preview.setPlainText(self.rows[index][3] if enabled else '')

    def selected_entry(self):
        book_id,kind,index,_=self.rows[self.list.currentRow()]
        book=self.books[book_id]
        entry=next(e for k,i,e in journal_entries(book) if k==kind and i==index)
        return book,kind,entry

    def toggle_flag(self):
        if not 0<=self.list.currentRow()<len(self.rows):return
        book_id,kind,index,_=self.rows[self.list.currentRow()]
        fresh=next((b for b in self.app.db.get_all_books() if b['id']==book_id),None)
        if fresh is None:return self.refresh()
        entries=[deepcopy(e) for k,i,e in journal_entries(fresh) if k==kind]
        if index>=len(entries) or entries[index].get('text')!=self.rows[self.list.currentRow()][3]:return self.refresh()
        field='favorite' if kind=='quotes' else 'pinned'
        entries[index][field]=not bool(entries[index].get(field))
        if self.app.operation(lambda:self.app.db.update_book(book_id,{kind:entries})):
            self.app.refresh(reuse_cards=True); self.refresh()

    def copy_entry(self):
        if 0<=self.list.currentRow()<len(self.rows):
            book,kind,entry=self.selected_entry(); QApplication.clipboard().setText(journal_text(book,entry))

    def export_entries(self):
        path,selected=QFileDialog.getSaveFileName(self,tx('Not ve alıntıları kaydet','Export notes & quotes'),'','Markdown (*.md);;Text (*.txt)')
        if not path:return
        if Path(path).suffix.lower() not in ('.md','.txt'):
            path+=('.md' if 'Markdown' in selected else '.txt')
            if Path(path).exists() and not confirm_delete(self,tx('Dosyanın üzerine yaz','Overwrite file'),str(Path(path).name),tx('Üzerine yaz','Overwrite')):return
        sections=[]
        for bid,kind,index,_ in self.rows:
            book=self.books[bid]; entry=next(e for k,i,e in journal_entries(book) if k==kind and i==index)
            sections.append(journal_text(book,entry))
        self.app.operation(lambda:Path(path).write_text('\n\n---\n\n'.join(sections),encoding='utf-8'))

    def png_card(self):
        if not 0<=self.list.currentRow()<len(self.rows):return
        book,kind,entry=self.selected_entry()
        if kind!='quotes':return
        doc=QTextDocument(); font=QFont('Georgia'); font.setPixelSize(34); doc.setDefaultFont(font); doc.setPlainText(journal_text(book,entry)); doc.setTextWidth(920)
        cursor=QTextCursor(doc); cursor.select(QTextCursor.Document); fmt=QTextCharFormat(); fmt.setForeground(QColor('#292334')); cursor.mergeCharFormat(fmt)
        height=max(650,int(doc.size().height())+160)
        if height>8000:
            from modern_ui import localized_notice
            localized_notice(self,tx('Alıntı kartı','Quote card'),tx('Bu alıntı kart için çok uzun; metin olarak dışa aktar.','This quote is too long for a card; export as text.')); return
        path,_=QFileDialog.getSaveFileName(self,tx('Alıntı kartını kaydet','Save quote card'),'','PNG (*.png)')
        if not path:return
        if not path.lower().endswith('.png'):
            path+='.png'
            if Path(path).exists() and not confirm_delete(self,tx('Dosyanın üzerine yaz','Overwrite file'),str(Path(path).name),tx('Üzerine yaz','Overwrite')):return
        image=QImage(1080,height,QImage.Format_ARGB32); image.fill(QColor('#F6F1FB')); painter=QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing); painter.fillRect(36,36,8,height-72,QColor('#613DC1')); painter.translate(80,(height-doc.size().height())/2); doc.drawContents(painter); painter.end()
        def save():
            if not image.save(path,'PNG'):raise OSError('Unable to save PNG.')
            return True
        self.app.operation(save)

    def open_entry(self):
        index = self.list.currentRow()
        if not 0 <= index < len(self.rows):
            return
        book_id, kind, entry_index, _ = self.rows[index]
        from book_details import BookDetails
        # The normal book editor owns the save operation and its unsaved-change protection.
        dialog = BookDetails(self.app, self.books[book_id])
        editor = dialog.notes if kind == 'notes' else dialog.quotes
        dialog.tabs.setCurrentWidget(editor)
        editor.items.setCurrentRow(entry_index)
        dialog.exec()
        if dialog.next_book is not None:
            self.app.open_book(dialog.next_book)
        dialog.deleteLater()
        self.refresh()


class DeletedBooksDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(tx('Silinen kitaplar', 'Deleted books'))
        resize_dialog(self, 580, 460)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.addWidget(label(self.windowTitle(), 'dialogTitle'))
        root.addWidget(label(tx('Silinen kitapları tek tek veya topluca geri alabilirsin. Otomatik silme yok.',
                                'Recover deleted books individually or together. Nothing is automatically purged.'), 'muted', True))
        self.list = QListWidget(self)
        self.list.setObjectName("deletedBooksList")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        root.addWidget(self.list, 1)
        self.count = label('', 'muted')
        root.addWidget(self.count)
        row = QHBoxLayout()
        self.restore_btn = button(tx('Seçileni geri yükle', 'Restore selected'), lambda: self.restore(False), 'primary')
        self.all_btn = button(tx('Tümünü geri yükle', 'Restore all'), lambda: self.restore(True))
        self.forget_btn = button(tx('Seçileni sil', 'Delete selected'), self.forget, 'danger')
        self.forget_all_btn = button(tx('Tümünü sil', 'Delete all'), self.forget_all, 'danger')
        for control in (self.restore_btn, self.all_btn):
            row.addWidget(control, 1)
        root.addLayout(row)
        remove_row = QHBoxLayout()
        for control in (self.forget_btn, self.forget_all_btn):
            control.setAutoDefault(False)
            remove_row.addWidget(control, 1)
        root.addLayout(remove_row)
        root.addWidget(label(tx('Kurtarma kaydını silmek önceki yedekleri ve kapak dosyalarını silmez.',
                                'Removing a recovery entry does not erase earlier backups or cover files.'), 'muted', True))
        root.addWidget(button(tx('Kapat', 'Close'), self.accept))
        self.list.itemSelectionChanged.connect(self.update_buttons)
        self.refresh()

    def refresh(self):
        self.books = self.app.db.get_deleted_books()
        self.list.clear()
        for book in self.books:
            item = QListWidgetItem(f'{book.get("title", "")} · {book.get("author", "")}')
            item.setData(Qt.ItemDataRole.UserRole, book['id'])
            self.list.addItem(item)
        self.count.setText(txf('{0} silinen kitap', '{0} deleted books', len(self.books)))
        self.update_buttons()

    def selected_ids(self):
        return [item.data(Qt.ItemDataRole.UserRole) for item in self.list.selectedItems()]

    def update_buttons(self):
        selected = bool(self.selected_ids())
        self.restore_btn.setEnabled(selected)
        self.forget_btn.setEnabled(selected)
        self.all_btn.setEnabled(bool(self.books))
        self.forget_all_btn.setEnabled(bool(self.books))

    def restore(self, all_books):
        ids = [b['id'] for b in self.books] if all_books else self.selected_ids()
        if ids and self.app.operation(lambda: self.app.db.restore_deleted(ids)):
            self.app.rebuild_lists()
            self.app.refresh()
            self.refresh()

    def forget(self):
        ids = self.selected_ids()
        if ids and confirm_delete(self, tx('Kurtarma kaydını sil', 'Remove recovery entry'),
                tx('Seçilen kitaplar artık bu ekrandan geri yüklenemez. Önceki yedekler etkilenmez. Devam edilsin mi?',
                   'Selected books can no longer be restored from this screen. Earlier backups are unaffected. Continue?'),
                tx('Kurtarma kaydını sil', 'Remove recovery entry')):
            if self.app.operation(lambda: self.app.db.forget_deleted(ids)):
                self.app.refresh()
                self.refresh()

    def forget_all(self):
        # Only purge the recovery IDs explicitly shown at confirmation time.
        ids = [book['id'] for book in self.books]
        if not ids:
            return
        if confirm_delete(self, tx('Tümünü sil', 'Delete all'),
                txf('{0} kurtarma kaydı silinecek. Bu kitaplar artık bu ekrandan geri yüklenemez. Önceki yedekler ve kapak dosyaları etkilenmez. Devam edilsin mi?',
                    'All {0} recovery entries will be removed. These books can no longer be restored from this screen. Earlier backups and cover files are unaffected. Continue?', len(ids)),
                tx('Tümünü sil', 'Delete all')):
            if self.app.operation(lambda: self.app.db.forget_deleted(ids)):
                self.app.refresh()
                self.refresh()

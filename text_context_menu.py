"""Localize Qt's built-in text editor menus without replacing their actions."""
from translations import get_language

# Qt action object names are stable across translated captions. Keep the native
# actions, their signals, enabled states, icons and platform shortcut labels.
ACTION_IDS = ('edit-undo', 'edit-redo', 'edit-cut', 'edit-copy', 'edit-paste',
              'edit-delete', 'select-all', 'link-copy')
LABELS = {
    'TR': ('Geri al', 'Yinele', 'Kes', 'Kopyala', 'Yapıştır', 'Sil', 'Tümünü seç', 'Bağlantı adresini kopyala'),
    'EN': ('&Undo', '&Redo', 'Cu&t', '&Copy', '&Paste', 'Delete', 'Select All', 'Copy &Link Location'),
    'BG': ('Отмени', 'Повтори', 'Изрежи', 'Копирай', 'Постави', 'Изтрий', 'Избери всичко', 'Копирай адреса на връзката'),
    'RU': ('Отменить', 'Повторить', 'Вырезать', 'Копировать', 'Вставить', 'Удалить', 'Выбрать всё', 'Копировать адрес ссылки'),
    'KO': ('실행 취소', '다시 실행', '잘라내기', '복사', '붙여넣기', '삭제', '모두 선택', '링크 주소 복사'),
    'JA': ('元に戻す', 'やり直す', '切り取り', 'コピー', '貼り付け', '削除', 'すべて選択', 'リンクのアドレスをコピー'),
    'ES': ('Deshacer', 'Rehacer', 'Cortar', 'Copiar', 'Pegar', 'Eliminar', 'Seleccionar todo', 'Copiar dirección del enlace'),
    'PT': ('Desfazer', 'Refazer', 'Recortar', 'Copiar', 'Colar', 'Excluir', 'Selecionar tudo', 'Copiar endereço do link'),
    'IT': ('Annulla', 'Ripeti', 'Taglia', 'Copia', 'Incolla', 'Elimina', 'Seleziona tutto', 'Copia indirizzo del collegamento'),
    'DE': ('Rückgängig', 'Wiederholen', 'Ausschneiden', 'Kopieren', 'Einfügen', 'Löschen', 'Alles auswählen', 'Linkadresse kopieren'),
    'FR': ('Annuler', 'Rétablir', 'Couper', 'Copier', 'Coller', 'Supprimer', 'Tout sélectionner', 'Copier l’adresse du lien'),
    'ZH': ('撤销', '重做', '剪切', '复制', '粘贴', '删除', '全选', '复制链接地址'),
}


def localized_action_text(action_id, original, code):
    """Translate only the caption, preserving Qt's tab-separated shortcut."""
    if action_id not in ACTION_IDS:
        return original
    _, separator, shortcut = original.partition('\t')
    label = LABELS.get(code, LABELS['EN'])[ACTION_IDS.index(action_id)]
    return label + separator + shortcut


def install_text_context_menus(app):
    """Install once per QApplication; always read the currently selected locale."""
    existing = getattr(app, '_shelfy_text_menu_filter', None)
    if existing is not None:
        return existing

    from PySide6.QtCore import QObject, QEvent
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit, QMenu

    class TextMenuFilter(QObject):
        def eventFilter(self, watched, event):
            if event.type() not in (QEvent.Type.Polish, QEvent.Type.Show):
                return False
            if not isinstance(watched, QMenu):
                return False
            parent = watched.parentWidget()
            # QLineEdit (also editable combo/spin boxes) uses qt_edit_menu.
            # QTextEdit/QPlainTextEdit menus may be parented to a viewport.
            is_line = (watched.objectName() == 'qt_edit_menu'
                       and isinstance(parent, QLineEdit))
            is_multiline = False
            if not watched.objectName() and parent is not None:
                is_multiline = (isinstance(parent, (QTextEdit, QPlainTextEdit))
                                or isinstance(parent.parentWidget(), (QTextEdit, QPlainTextEdit)))
            if not (is_line or is_multiline):
                return False
            # Some Qt menu internals derive shortcut fonts from pointSizeF().
            # Pixel-sized fonts report -1 for that property. Keep the menu's
            # family/weight but provide a positive point size when necessary.
            font = QFont(watched.font())
            if font.pointSizeF() <= 0:
                pixels = font.pixelSize()
                dpi = max(1, watched.logicalDpiY())
                font.setPointSizeF(max(1.0, pixels * 72.0 / dpi) if pixels > 0 else 9.75)
                watched.setFont(font)
            code = get_language()
            changed = False
            for action in watched.actions():
                original = action.text()
                caption = localized_action_text(action.objectName(), original, code)
                if caption != original:
                    action.setText(caption)
                    changed = True
            if changed and event.type() == QEvent.Type.Show:
                watched.adjustSize()
            return False

    handler = TextMenuFilter(app)
    app.installEventFilter(handler)
    app._shelfy_text_menu_filter = handler
    return handler

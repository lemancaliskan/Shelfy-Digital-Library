"""Offline interface translations. Stored record values remain language-independent."""
import json
from pathlib import Path
from functools import lru_cache

LANG_EN = {
    "app_title": "Shelfy - Digital Library Management",
    "all": "All",
    "add_book": "Add Book",
    "warning": "Warning",
    "error": "Error",
    "delete_confirm": "Delete Confirmation",
    "book_delete_msg": "Are you sure you want to delete '{title}'?",
    "new_list_title": "Create New List",
    "list_name": "List Name",
    "cancel": "Cancel",
    "search_placeholder": "Search books...",
    "reading_status": "READING STATUS",
    "read": "Read",
    "in_progress": "Reading",
    "unread": "To Read",
    "stock_status": "STOCK STATUS",
    "available": "Owned",
    "borrowed": "Lent out",
    "borrowed_in": "Borrowed in",
    "wishlist": "Wishlist",
    "sort_author": "Author A–Z",
    "sort_rating": "Highest rating",
    "sort_pages": "Most pages",
    "sort_due": "Earliest due date",
    "sort_series": "Series order",
    "list_delete": "Delete List",
    "list_delete_confirm": "Are you sure you want to delete the '{selected}' list?",
    "add_new_book": "Add New Book",
    "browse": "Browse",
    "select_cover": "Select Cover Image",
    "no_title": "No Title",
    "unknown": "Unknown",
    "category": "Category",
    "edit_book": "Edit Book",
    "manage_lists": "Manage Lists",
    "save": "Save",
    "sort_by": "Sort By",
    "sort_newest": "Newest First",
    "sort_oldest": "Oldest First",
    "sort_az": "A to Z",
    "sort_za": "Z to A",
}

LANG_TR = {
    "app_title": "Shelfy - Dijital Kütüphane Yönetimi",
    "all": "Tümü",
    "add_book": "Kitap Ekle",
    "warning": "Uyarı",
    "error": "Hata",
    "delete_confirm": "Silme Onayı",
    "book_delete_msg": "'{title}' kitabını silmek istiyor musunuz?",
    "new_list_title": "Yeni Liste Oluştur",
    "list_name": "Liste Adı",
    "cancel": "İptal",
    "search_placeholder": "Kitap ara...",
    "reading_status": "OKUMA DURUMU",
    "read": "Okundu",
    "in_progress": "Okunuyor",
    "unread": "Okunacak",
    "stock_status": "STOK DURUMU",
    "available": "Elimde",
    "borrowed": "Ödünç Verildi",
    "borrowed_in": "Ödünç Alındı",
    "wishlist": "İstek Listesi",
    "sort_author": "Yazar A–Z",
    "sort_rating": "En yüksek puan",
    "sort_pages": "En çok sayfa",
    "sort_due": "En yakın iade",
    "sort_series": "Seri sırası",
    "list_delete": "Liste Silme",
    "list_delete_confirm": "'{selected}' listesini silmek istediğinizden emin misiniz?",
    "add_new_book": "Yeni Kitap Ekle",
    "browse": "Gözat",
    "select_cover": "Kapak Resmi Seç",
    "no_title": "Başlık Yok",
    "unknown": "Bilinmiyor",
    "category": "Kategori",
    "edit_book": "Kitabı Düzenle",
    "manage_lists": "Listeleri Yönet",
    "save": "Kaydet",
    "sort_by": "Sıralama",
    "sort_newest": "Son Eklenen",
    "sort_oldest": "İlk Eklenen",
    "sort_az": "A'dan Z'ye",
    "sort_za": "Z'den A'ya",
}

# Stable IDs: do not translate persisted setting values or book metadata.
LANGUAGES = (
    ('Türkçe', 'TR', 'tr_TR'), ('English', 'EN', 'en_US'),
    ('Български', 'BG', 'bg_BG'), ('Русский', 'RU', 'ru_RU'),
    ('한국어', 'KO', 'ko_KR'), ('日本語', 'JA', 'ja_JP'),
    ('Español', 'ES', 'es_ES'), ('Português (Brasil)', 'PT', 'pt_BR'),
    ('Italiano', 'IT', 'it_IT'), ('Deutsch', 'DE', 'de_DE'),
    ('Français', 'FR', 'fr_FR'), ('简体中文', 'ZH', 'zh_CN'),
)
LANGUAGE_CODES = tuple(code for _, code, _ in LANGUAGES)
_current_lang = 'TR'


def set_language(lang_code):
    global _current_lang
    _current_lang = lang_code if lang_code in LANGUAGE_CODES else 'TR'


def get_language():
    return _current_lang


def language_options():
    return [(name, code) for name, code, _ in LANGUAGES]


def locale_name():
    return next(locale for _, code, locale in LANGUAGES if code == _current_lang)


@lru_cache(maxsize=10)
def _catalog(code):
    try:
        return json.loads((Path(__file__).resolve().parent / 'i18n' / (code.lower() + '.json')).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def get_text(key):
    if _current_lang == 'TR':
        return LANG_TR.get(key, key)
    if _current_lang == 'EN':
        return LANG_EN.get(key, key)
    return _catalog(_current_lang).get('keys', {}).get(key, LANG_EN.get(key, key))


def translate(tr, en):
    if _current_lang == 'TR':
        return tr
    if _current_lang == 'EN':
        return en
    catalog = _catalog(_current_lang)
    return catalog.get('pairs', {}).get(tr + '\x1f' + en, catalog.get('phrases', {}).get(en, en))


def translate_format(tr, en, *values):
    # Format only known UI templates, never search/replace user content.
    return translate(tr, en).format(*values)


def format_book_count(count):
    if _current_lang == 'TR':
        return f'{count} kitap'
    if _current_lang == 'EN':
        return f'{count} book' if count == 1 else f'{count} books'
    return translate_format('{0} kitap', '{0} books', count)

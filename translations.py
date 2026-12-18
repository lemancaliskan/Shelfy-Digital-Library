"""English and Turkish interface translations."""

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

_current_lang = "TR"


def set_language(lang_code):
    global _current_lang
    _current_lang = lang_code


def get_language():
    return _current_lang


def get_text(key):
    translations = LANG_TR if _current_lang == "TR" else LANG_EN
    return translations.get(key, key)

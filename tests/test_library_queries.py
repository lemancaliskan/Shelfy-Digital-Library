"""Regression tests for the search and filter rules used by the UI."""
import unittest

from data_manager import filter_books


class LibraryQueryTests(unittest.TestCase):
    def setUp(self):
        self.books = [
            {"title": "İstanbul", "author": "A", "category": "All", "lists": ["Tarih", "Favorilerim"], "reading_status": "read"},
            {"title": "Işık", "author": "B", "category": "Roman", "owned": False, "reading_status": "unread"},
            {"title": "Deneme", "author": "C", "is_favorite": True, "reading_status": "in_progress"},
        ]

    def test_turkish_search(self):
        self.assertEqual(filter_books(self.books, query="istanbul"), [self.books[0]])
        self.assertEqual(filter_books(self.books, query="ışık"), [self.books[1]])

    def test_favorite_compatibility(self):
        self.assertEqual(filter_books(self.books, scope=("favorites", "")), [self.books[2], self.books[0]])

    def test_collection_scope(self):
        self.assertEqual(filter_books(self.books, scope=("list", "Tarih")), [self.books[0]])

    def test_scope_and_filter_are_combined(self):
        self.assertEqual(filter_books(self.books, scope=("read", ""), filters={"status": "unread"}), [])

    def test_category_is_literal(self):
        self.assertEqual(filter_books(self.books, filters={"category": "All"}), [self.books[0]])

    def test_borrowed_scope(self):
        self.assertEqual(filter_books(self.books, scope=("borrowed", "")), [self.books[1]])

    def test_sort_does_not_mutate_source(self):
        original = self.books.copy()
        self.assertEqual(filter_books(self.books, sort_by="sort_newest"), original[: : -1])
        self.assertEqual(filter_books(self.books, sort_by="sort_oldest"), original)
        self.assertEqual(self.books, original)

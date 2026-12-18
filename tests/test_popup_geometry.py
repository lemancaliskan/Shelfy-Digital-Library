"""Regression tests for screen-aware menu placement."""
from unittest import TestCase
from popup_geometry import menu_position


class PopupGeometryTests(TestCase):
    def test_flips_above_anchor_near_taskbar(self):
        self.assertEqual(menu_position((380, 520, 28, 28), (145, 245), (0, 0, 1365, 720)), (263, 271))

    def test_opens_below_when_space_is_available(self):
        self.assertEqual(menu_position((380, 120, 28, 28), (145, 245), (0, 0, 1365, 720)), (263, 152))

    def test_clamps_left_and_right_edges(self):
        self.assertEqual(menu_position((0, 120, 1, 1), (145, 245), (0, 0, 1365, 720))[0], 8)
        self.assertEqual(menu_position((1360, 120, 28, 28), (145, 245), (0, 0, 1365, 720))[0], 1212)

    def test_negative_monitor_coordinates_and_top_taskbar(self):
        x, y = menu_position((-1100, 900, 28, 28), (200, 250), (-1920, 40, 1920, 1000))
        self.assertEqual((x, y), (-1272, 646))

    def test_neither_side_fits_but_menu_fits_screen(self):
        x, y = menu_position((100, 100, 28, 28), (150, 170), (0, 0, 320, 240))
        self.assertGreaterEqual(y, 8)
        self.assertLessEqual(y + 170, 232)
        self.assertGreaterEqual(x, 8)

    def test_oversized_menu_uses_screen_origin_without_negative_overflow(self):
        self.assertEqual(menu_position((40, 40, 28, 28), (400, 300), (0, 0, 320, 240)), (0, 0))

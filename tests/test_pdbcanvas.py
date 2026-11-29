import unittest
from types import SimpleNamespace
from unittest.mock import patch

try:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Gdk, GLib, Gtk, PangoCairo

    from pymbook.pdbcanvas import PDBCanvas
except (ImportError, ValueError):
    Gdk = GLib = Gtk = PangoCairo = PDBCanvas = None


class LongBook:
    chapters = 2
    text = "甲乙丙丁戊己庚辛壬癸子丑寅卯" * 200

    def chapter(self, chapter_number):
        return self.text


@unittest.skipIf(Gtk is None, "GTK 3/PyGObject are unavailable")
class PDBCanvasResizeTests(unittest.TestCase):
    def settle_gtk(self):
        loop = GLib.MainLoop()
        GLib.timeout_add(250, loop.quit)
        loop.run()

    def test_resize_keeps_the_same_text_position_visible(self):
        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        window = Gtk.OffscreenWindow()
        self.addCleanup(window.destroy)
        canvas = PDBCanvas()
        canvas.set_size_request(640, 480)
        window.add(canvas)
        window.show_all()
        self.settle_gtk()
        self.addCleanup(
            lambda: GLib.source_remove(canvas.timer) if canvas.timer else None)

        book = LongBook()
        canvas.set_pdb(book)
        canvas.set_chapter(1)
        canvas.scroll_event(
            canvas, SimpleNamespace(direction=Gdk.ScrollDirection.DOWN))
        self.settle_gtk()

        current_page = canvas.source[canvas.datasource.current_page]
        chapter, text_offset = current_page[0], current_page[3]
        old_allocation = canvas.get_allocation()

        canvas.set_size_request(360, 300)
        window.set_size_request(360, 300)
        window.resize(360, 300)
        self.settle_gtk()

        new_allocation = canvas.get_allocation()
        current_page = canvas.source[canvas.datasource.current_page]
        self.assertNotEqual(
            (old_allocation.width, old_allocation.height),
            (new_allocation.width, new_allocation.height))
        self.assertEqual(current_page[0], chapter)
        self.assertLessEqual(current_page[3], text_offset)
        following_pages = [
            page[3] for page in
            canvas.source[canvas.datasource.current_page + 1:]
            if page[0] == chapter
        ]
        if following_pages:
            self.assertGreater(following_pages[0], text_offset)
        else:
            self.assertLess(text_offset, len(book.chapter(chapter)))

    def test_set_pdb_uses_pages_precomputed_for_the_current_layout(self):
        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        window = Gtk.OffscreenWindow()
        self.addCleanup(window.destroy)
        canvas = PDBCanvas()
        canvas.set_size_request(640, 480)
        window.add(canvas)
        window.show_all()
        self.settle_gtk()

        book = LongBook()
        pages = [(0, 0, [["cached"]], 0)]
        _, layout = canvas.get_page_layout()
        with patch("pymbook.pdbcanvas.convert_pdb_to_pages") as convert:
            canvas.set_pdb(book, pages, layout)

        convert.assert_not_called()
        self.assertIs(canvas.source, pages)
        self.assertEqual(canvas.datasource.get_current_page(), pages[0])

    def test_set_pdb_recalculates_pages_when_font_changes(self):
        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        window = Gtk.OffscreenWindow()
        self.addCleanup(window.destroy)
        canvas = PDBCanvas()
        canvas.set_size_request(640, 480)
        window.add(canvas)
        window.show_all()
        self.settle_gtk()

        book = LongBook()
        _, layout = canvas.get_page_layout()
        pages = [(0, 0, [["cached"]], 0)]
        canvas.set_font("Sans %d" % canvas.font_size)
        with patch("pymbook.pdbcanvas.convert_pdb_to_pages") as convert:
            canvas.set_pdb(book, pages, layout)

        convert.assert_called_once()
        self.assertIsNot(canvas.source, pages)

    def test_spacing_changes_page_layout_and_glyph_cells(self):
        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        window = Gtk.OffscreenWindow()
        self.addCleanup(window.destroy)
        canvas = PDBCanvas()
        canvas.set_size_request(640, 480)
        window.add(canvas)
        window.show_all()
        self.settle_gtk()

        _, original_layout = canvas.get_page_layout()
        base_width, base_height = canvas._get_cell_size()
        canvas.set_spacing(20, 10)
        _, spaced_layout = canvas.get_page_layout()
        spaced_width, spaced_height = canvas._get_cell_size()

        self.assertEqual(spaced_layout[4], 20)
        self.assertEqual(spaced_layout[5], 10)
        self.assertGreater(spaced_width, base_width)
        self.assertGreater(spaced_height, base_height)
        self.assertNotEqual(original_layout, spaced_layout)

    def test_negative_spacing_reflows_and_preserves_reading_position(self):
        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        window = Gtk.OffscreenWindow()
        self.addCleanup(window.destroy)
        canvas = PDBCanvas()
        canvas.set_size_request(640, 480)
        window.add(canvas)
        window.show_all()
        self.settle_gtk()

        canvas.set_spacing(12, 0)
        _, original_height = canvas._get_cell_size()
        canvas.set_pdb(LongBook())
        canvas.set_chapter(1)
        canvas.set_page(canvas.page + 1)
        chapter, _, _, offset = canvas.source[canvas.page]
        old_source = canvas.source

        with patch.object(canvas, "redraw_canvas") as redraw:
            canvas.set_spacing(12, -2)

        _, new_height = canvas._get_cell_size()
        self.assertEqual(new_height, original_height - 2)
        self.assertIsNot(canvas.source, old_source)
        self.assertEqual(canvas.source[canvas.page][0], chapter)
        self.assertLessEqual(canvas.source[canvas.page][3], offset)
        following = canvas.source[canvas.page + 1:]
        if following and following[0][0] == chapter:
            self.assertGreater(following[0][3], offset)
        redraw.assert_called_once()

    def test_extreme_negative_spacing_keeps_positive_safe_step(self):
        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        canvas = PDBCanvas()
        canvas.set_spacing(12, -100)
        _, height = canvas._get_cell_size()
        context = canvas.create_pango_context()
        from gi.repository import Pango
        layout = Pango.Layout.new(context)
        description = Pango.FontDescription(canvas.font_name)
        description.set_absolute_size(canvas.font_size * Pango.SCALE)
        layout.set_font_description(description)
        layout.set_text("國", -1)
        baseline = (layout.get_baseline() + Pango.SCALE - 1) // Pango.SCALE
        self.assertGreaterEqual(height, baseline)

    def test_default_spacing_renders_mixed_glyphs_without_overlap(self):
        import cairo

        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        window = Gtk.OffscreenWindow()
        self.addCleanup(window.destroy)
        canvas = PDBCanvas()
        canvas.set_size_request(640, 480)
        window.add(canvas)
        window.show_all()
        self.settle_gtk()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 480)
        context = cairo.Context(surface)
        page = (0, 0, [list("國你。A，")], 0)
        available_fonts = {
            family.get_name()
            for family in PangoCairo.FontMap.get_default().list_families()
        }

        for family, size in (("Noto Sans CJK TC", 16),
                             ("Noto Serif CJK TC", 24)):
            with self.subTest(font=family, size=size):
                if family not in available_fonts:
                    self.skipTest(f"{family} is unavailable")
                canvas.set_font(f"{family} {size}")
                _, layout = canvas.get_page_layout()
                canvas.set_pdb(LongBook(), [page], layout)
                ink_boxes = []

                def record_layout(context, text_layout):
                    _, y = context.get_current_point()
                    ink, _ = text_layout.get_pixel_extents()
                    ink_boxes.append((y + ink.y, y + ink.y + ink.height))

                with patch("pymbook.pdbcanvas.PangoCairo.show_layout",
                           side_effect=record_layout):
                    canvas.expose(canvas, context)

                self.assertEqual(len(ink_boxes), 5)
                self.assertGreaterEqual(ink_boxes[0][0], 0)
                self.assertLessEqual(ink_boxes[-1][1], 480)
                for previous, current in zip(ink_boxes, ink_boxes[1:]):
                    self.assertLessEqual(previous[1], current[0])

    def test_expose_renders_each_glyph_with_pango(self):
        import cairo

        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest("No GTK display is available")

        window = Gtk.OffscreenWindow()
        self.addCleanup(window.destroy)
        canvas = PDBCanvas()
        canvas.set_size_request(640, 480)
        window.add(canvas)
        window.show_all()
        self.settle_gtk()

        book = LongBook()
        page = (0, 0, [["甲", "乙"]], 0)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 480)
        context = cairo.Context(surface)
        original_show_layout = PangoCairo.show_layout
        rendered_text = []

        def record_layout(context, text_layout):
            rendered_text.append(text_layout.get_text())
            ink, _ = text_layout.get_pixel_extents()
            self.assertGreater(ink.width, 0)
            self.assertGreater(ink.height, 0)
            original_show_layout(context, text_layout)

        with patch(
                "pymbook.pdbcanvas.PangoCairo.show_layout",
                side_effect=record_layout):
            for font_size in (17, 18):
                canvas.set_font("%s %d" % (canvas.font_name, font_size))
                _, layout = canvas.get_page_layout()
                canvas.set_pdb(book, [page], layout)
                canvas.expose(canvas, context)

        self.assertEqual(rendered_text, ["甲", "乙", "甲", "乙"])

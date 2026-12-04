"""Check SNI icon encoding and smooth scaling with the system image library."""
import importlib.machinery
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    import dbus
except ImportError:
    GdkPixbuf = None


@unittest.skipIf(GdkPixbuf is None, "GdkPixbuf and D-Bus Python bindings required")
class IconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tray_dir = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(tray_dir))
        loader = importlib.machinery.SourceFileLoader("cdex_sni_bridge", str(tray_dir / "cdex-sni-bridge"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        cls.bridge = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.bridge)

    def decode(self, icon):
        loader = GdkPixbuf.PixbufLoader.new_with_type("ico")
        loader.write(icon)
        loader.close()
        return loader.get_pixbuf()

    def test_preserves_alpha_and_smoothly_scales(self):
        # A hard vertical edge should produce intermediate colors when reduced.
        argb = bytes(channel for y in range(24) for x in range(24)
                     for channel in (255 if x < 12 else 128, 255 if x < 12 else 0, 0, 0))
        icon = self.bridge.make_ico([(24, 24, argb)], (16, 16))
        pixbuf = self.decode(icon)
        self.assertEqual((pixbuf.get_width(), pixbuf.get_height()), (16, 16))
        pixels = pixbuf.get_pixels()
        stride = pixbuf.get_rowstride()
        reds = [pixels[8 * stride + x * 4] for x in range(16)]
        alphas = [pixels[8 * stride + x * 4 + 3] for x in range(16)]
        self.assertTrue(any(0 < value < 255 for value in reds), reds)
        self.assertTrue(any(128 < value < 255 for value in alphas), alphas)

    def test_preserves_aspect_ratio_with_transparent_padding(self):
        argb = bytes((255, 255, 0, 0)) * (16 * 24)
        pixbuf = self.decode(self.bridge.make_ico([(16, 24, argb)], (24, 24)))
        pixels = pixbuf.get_pixels()
        stride = pixbuf.get_rowstride()
        self.assertEqual(pixels[12 * stride + 3], 0)
        self.assertEqual(pixels[12 * stride + 12 * 4 + 3], 255)

    def test_rejects_invalid_pixels(self):
        with self.assertRaises(ValueError):
            self.bridge.make_ico([(16, 16, b"short")], (16, 16))

    def load_properties(self, properties):
        item = {"ready": True}
        probe = SimpleNamespace(items={"test": item}, icon_size=(16, 16),
                                _send_item=lambda item: None)
        with patch.object(self.bridge.dbus, "Interface"):
            self.bridge.StatusNotifierHost._complete_item_load(
                probe, "test", item, None, None, "org.kde.StatusNotifierItem", properties,
            )
        return self.decode(item["icon"])

    def test_isolates_icon_theme_paths(self):
        theme = self.bridge.Gtk.IconTheme.get_default()
        if theme is None:
            self.skipTest("GTK display required")
        original_paths = theme.get_search_path()
        name = "cdex-test-" + uuid4().hex
        with tempfile.TemporaryDirectory() as directory:
            folders = [Path(directory) / "first", Path(directory) / "second"]
            colors = [0xff0000ff, 0x00ff00ff]
            for folder, color in zip(folders, colors):
                folder.mkdir()
                image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 16, 16)
                image.fill(color)
                image.savev(str(folder / (name + ".png")), "png", [], [])
            for folder, expected in ((folders[0], (255, 0, 0, 255)),
                                     (folders[1], (0, 255, 0, 255)),
                                     (folders[0], (255, 0, 0, 255))):
                with self.subTest(folder=folder):
                    image = self.load_properties({"IconName": name, "IconThemePath": str(folder)})
                    self.assertEqual(tuple(image.get_pixels()[:4]), expected)
                    self.assertEqual(theme.get_search_path(), original_paths)

            # A later item without its own path must not see either private folder.
            image = self.load_properties({"IconName": name,
                                          "IconPixmap": [(16, 16, bytes((255, 0, 0, 255)) * 256)]})
            self.assertEqual(tuple(image.get_pixels()[:4]), (0, 0, 255, 255))

    def test_keeps_system_icon_search_with_private_path(self):
        theme = self.bridge.Gtk.IconTheme.get_default()
        if theme is None:
            self.skipTest("GTK display required")
        original_paths = theme.get_search_path()
        name = "cdex-test-" + uuid4().hex
        with tempfile.TemporaryDirectory() as directory:
            image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 16, 16)
            image.fill(0xff0000ff)
            image.savev(str(Path(directory) / (name + ".png")), "png", [], [])
            try:
                theme.set_search_path(original_paths + [directory])
                result = self.load_properties({"IconName": name, "IconThemePath": directory + "/missing"})
                self.assertEqual(tuple(result.get_pixels()[:4]), (255, 0, 0, 255))
                self.assertEqual(theme.get_search_path(), original_paths + [directory])
            finally:
                theme.set_search_path(original_paths)

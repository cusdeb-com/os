"""Check SNI icon encoding and smooth scaling with the system image library."""
import importlib.machinery
import importlib.util
import sys
import unittest
from pathlib import Path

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

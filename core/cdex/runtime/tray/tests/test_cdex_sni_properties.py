"""Check asynchronous SNI interface fallback without a live D-Bus service."""
import importlib.machinery
import importlib.util
import sys
import unittest
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import ANY, Mock

try:
    import dbus
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("DbusmenuGtk3", "0.4")
    BRIDGE_DEPENDENCIES = True
except (ImportError, ValueError):
    BRIDGE_DEPENDENCIES = False


@unittest.skipUnless(BRIDGE_DEPENDENCIES, "GTK and D-Bus Python bindings required")
class PropertyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tray_dir = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(tray_dir))
        loader = importlib.machinery.SourceFileLoader(
            "cdex_sni_bridge_properties", str(tray_dir / "cdex-sni-bridge"),
        )
        spec = importlib.util.spec_from_loader(loader.name, loader)
        cls.bridge = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.bridge)

    def setUp(self):
        self.host = SimpleNamespace()
        self.host._get_item_properties = MethodType(
            self.bridge.StatusNotifierHost._get_item_properties, self.host,
        )
        self.props = Mock()
        self.loaded = Mock()
        self.failed = Mock()

    def test_kde_success_does_not_query_freedesktop(self):
        self.host._get_item_properties(self.props, self.loaded, self.failed)
        self.props.GetAll.assert_called_once_with(
            "org.kde.StatusNotifierItem",
            reply_handler=ANY,
            error_handler=ANY,
            timeout=2,
        )
        properties = {"Id": "example"}
        self.props.GetAll.call_args.kwargs["reply_handler"](properties)
        self.loaded.assert_called_once_with("org.kde.StatusNotifierItem", properties)
        self.failed.assert_not_called()
        self.assertEqual(self.props.GetAll.call_count, 1)

    def test_falls_back_only_after_kde_fails(self):
        self.host._get_item_properties(self.props, self.loaded, self.failed)
        self.assertEqual(self.props.GetAll.call_count, 1)
        self.props.GetAll.call_args.kwargs["error_handler"](Exception("Unsupported interface"))
        self.assertEqual(self.props.GetAll.call_count, 2)
        self.assertEqual(
            self.props.GetAll.call_args.args, ("org.freedesktop.StatusNotifierItem",),
        )
        properties = {"Id": "freedesktop-only"}
        self.props.GetAll.call_args.kwargs["reply_handler"](properties)
        self.loaded.assert_called_once_with("org.freedesktop.StatusNotifierItem", properties)
        self.failed.assert_not_called()

    def test_reports_failure_after_both_interfaces_fail(self):
        self.host._get_item_properties(self.props, self.loaded, self.failed)
        self.props.GetAll.call_args.kwargs["error_handler"](Exception("No KDE interface"))
        error = Exception("No freedesktop interface")
        self.props.GetAll.call_args.kwargs["error_handler"](error)
        self.failed.assert_called_once_with(error)
        self.loaded.assert_not_called()
        self.assertEqual(self.props.GetAll.call_count, 2)

    def test_empty_properties_also_try_the_fallback(self):
        self.host._get_item_properties(self.props, self.loaded, self.failed)
        self.props.GetAll.call_args.kwargs["reply_handler"]({})
        self.assertEqual(self.props.GetAll.call_count, 2)
        self.props.GetAll.call_args.kwargs["reply_handler"]({})
        self.failed.assert_called_once_with(None)
        self.loaded.assert_not_called()

    def test_pending_address_does_not_block_another_address(self):
        other_props, other_loaded = Mock(), Mock()
        self.host._get_item_properties(self.props, self.loaded, self.failed)
        self.host._get_item_properties(other_props, other_loaded, self.failed)
        self.props.GetAll.assert_called_once()
        other_props.GetAll.assert_called_once()
        properties = {"Id": "other"}
        other_props.GetAll.call_args.kwargs["reply_handler"](properties)
        other_loaded.assert_called_once_with("org.kde.StatusNotifierItem", properties)
        self.loaded.assert_not_called()

    def test_removed_item_drops_late_replies_and_errors(self):
        for callback, value in (("reply_handler", {"Id": "removed"}),
                                ("error_handler", Exception("Unsupported interface"))):
            with self.subTest(callback=callback):
                self.props.reset_mock()
                current = True
                self.host._get_item_properties(
                    self.props, self.loaded, self.failed, is_current=lambda: current,
                )
                current = False
                self.props.GetAll.call_args.kwargs[callback](value)
                self.loaded.assert_not_called()
                self.failed.assert_not_called()
                self.assertEqual(self.props.GetAll.call_count, 1)

"""Verify tray protocol encoding and bookkeeping without a desktop session."""

import unittest

from cdex_sni_protocol import (
    MAX_SET_LINE_BYTES,
    UpdateCoalescer,
    TrayIdAllocator,
    format_set_message,
    helper_retry_delay,
    parse_helper_message,
    registered_item_key,
    recoverable_service_names,
)


class TrayIdAllocatorTests(unittest.TestCase):
    def test_allocates_monotonically_and_skips_occupied_ids(self):
        """Allocate in ascending order while skipping IDs already in use."""
        allocator = TrayIdAllocator()
        self.assertEqual(allocator.allocate(()), 1)
        self.assertEqual(allocator.allocate((2,)), 3)
        self.assertEqual(allocator.allocate(()), 4)

    def test_wraps_and_skips_occupied_ids(self):
        """Resume at the first free ID after reaching the protocol limit."""
        allocator = TrayIdAllocator(65535)
        self.assertEqual(allocator.allocate(()), 65535)
        self.assertEqual(allocator.allocate((1,)), 2)

    def test_released_low_id_is_not_immediately_reused(self):
        """Continue forward even when an earlier ID becomes free."""
        allocator = TrayIdAllocator()
        self.assertEqual(allocator.allocate(()), 1)
        self.assertEqual(allocator.allocate(()), 2)
        self.assertEqual(allocator.allocate((2,)), 3)

    def test_returns_none_when_all_ids_are_occupied(self):
        """Return None when the entire usable ID range is occupied."""
        allocator = TrayIdAllocator()
        self.assertIsNone(allocator.allocate(range(1, 65536)))


class RecoveryTests(unittest.TestCase):
    def test_aliases_for_one_object_share_a_key(self):
        """Distinguish owners and paths while collapsing aliases for one item."""
        items = {}
        items[registered_item_key(":1.42", "/StatusNotifierItem")] = "alias one"
        items[registered_item_key(":1.42", "/StatusNotifierItem")] = "alias two"
        self.assertEqual(len(items), 1)
        self.assertNotEqual(
            registered_item_key(":1.42", "/StatusNotifierItem"),
            registered_item_key(":1.42", "/AlternateItem"),
        )
        self.assertNotEqual(
            registered_item_key(":1.42", "/StatusNotifierItem"),
            registered_item_key(":1.43", "/StatusNotifierItem"),
        )

    def test_helper_retries_back_off_and_respect_the_window_limit(self):
        """Increase the delay and wait for the oldest attempt to expire."""
        self.assertEqual(helper_retry_delay([0, 1, 2, 3], 3), 8)
        self.assertEqual(helper_retry_delay([0, 1, 2, 3, 4], 10), 50)

    def test_recovers_multiple_named_items_from_one_owner(self):
        """Keep both service names and omit their owner's unique-name fallback."""
        first = "org.freedesktop.StatusNotifierItem-42-1"
        second = "org.freedesktop.StatusNotifierItem-42-2"
        unique = ":1.42"
        unrelated = ":1.73"
        names = recoverable_service_names(
            [first, second], [unique, unrelated],
            {first: unique, second: unique, unique: unique, unrelated: unrelated},
        )
        self.assertEqual(names, [first, second, unrelated])


class ProtocolTests(unittest.TestCase):
    def test_formats_set_with_hex_icon_and_utf8_tooltip(self):
        """Encode binary icon bytes and a non-ASCII tooltip as hex."""
        message = format_set_message(7, b"\x00\xff", "Копировать")
        self.assertEqual(message, b"SET 7 00ff d09ad0bed0bfd0b8d180d0bed0b2d0b0d182d18c\n")
        self.assertLessEqual(len(message), MAX_SET_LINE_BYTES)

    def test_formats_empty_tooltip_and_limits_utf16_units(self):
        """Mark an empty tooltip and truncate Unicode at a character boundary."""
        self.assertEqual(format_set_message(1, b"ico", ""), b"SET 1 69636f -\n")
        message = format_set_message(1, b"ico", "😀" * 100)
        tooltip = bytes.fromhex(message.decode().split()[3]).decode()
        self.assertEqual(len(tooltip.encode("utf-16-le")) // 2, 126)

    def test_rejects_oversized_set(self):
        """Reject a SET line that would exceed the message size limit."""
        with self.assertRaises(ValueError):
            format_set_message(1, b"x" * MAX_SET_LINE_BYTES, "tip")

    def test_parses_hello_result_and_event(self):
        """Decode message types and accept Windows line endings."""
        self.assertEqual(parse_helper_message(b"HELLO 2 16 16\r\n"), ("HELLO", 2, 16, 16))
        self.assertEqual(parse_helper_message(bytearray(b"HELLO 2 20 24\r")), ("HELLO", 2, 20, 24))
        self.assertEqual(parse_helper_message("HELLO 2 48 48\n"), ("HELLO", 2, 40, 40))
        self.assertEqual(parse_helper_message("RESULT SET 9 0\n"), ("RESULT", "SET", 9, False))
        self.assertEqual(
            parse_helper_message("EVENT 9 CONTEXT -10 42\n"),
            ("EVENT", 9, "CONTEXT", -10, 42),
        )

    def test_rejects_malformed_messages(self):
        """Reject invalid fields, out-of-range values and multiple lines."""
        for line in ("HELLO x", "HELLO 1", "HELLO 2 0 16", "HELLO 2 16 -1",
                     "RESULT SET 0 1", "RESULT OTHER 1 1",
                     "EVENT 1 DOUBLE 0 0", "EVENT 1 ACTIVATE 2147483648 0",
                     "EVENT 1 ACTIVATE 0 0\nEVENT 2 CONTEXT 1 1"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_helper_message(line)


class UpdateCoalescerTests(unittest.TestCase):
    def test_burst_keeps_latest_value_without_extending_deadline(self):
        """Deliver the latest value once, at the original deadline."""
        updates = UpdateCoalescer(interval=0.1)
        updates.schedule("item", "first", now=1.0)
        updates.schedule("item", "latest", now=1.06)
        self.assertEqual(updates.pop_due(1.09), [])
        self.assertEqual(updates.pop_due(1.1), [("item", "latest")])
        self.assertEqual(updates.pop_due(2.0), [])

    def test_different_icons_have_independent_deadlines(self):
        """Keep each icon on its own update schedule."""
        updates = UpdateCoalescer(interval=0.1)
        updates.schedule("one", "a", now=1.0)
        updates.schedule("two", "b", now=1.05)
        self.assertEqual(updates.pop_due(1.1), [("one", "a")])
        self.assertAlmostEqual(updates.next_delay(1.1), 0.05)


if __name__ == "__main__":
    unittest.main()

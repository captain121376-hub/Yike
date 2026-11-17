import sys
import unittest
from unittest.mock import Mock, patch


@unittest.skipUnless(sys.platform == 'darwin', 'AppKit')
class NativeInputTests(unittest.TestCase):
    def test_flags_changed_complete_taps_and_duplicate(self):
        import AppKit
        from yike_input import NativeKeyboard
        from yike_gesture import DoubleTap
        gesture = DoubleTap()
        triggered = []
        clock = [0.]
        def dispatch(key, pressed):
            if gesture.event(key, pressed, {'ctrl'}, .4, clock[0]):
                triggered.append(True)
        listener = NativeKeyboard(lambda k: dispatch(k, True), lambda k: dispatch(k, False), {59: 'ctrl'})
        for now, flags in [(1., 1 << 18), (1.06, 0), (1.16, 1 << 18), (1.22, 0)]:
            clock[0] = now
            event = Mock()
            event.keyCode.return_value = 59
            event.type.return_value = AppKit.NSEventTypeFlagsChanged
            event.modifierFlags.return_value = flags
            event.timestamp.return_value = now
            listener.handle(event)
            listener.handle(event)  # duplicate local/global input must be ignored
        self.assertEqual(triggered, [True])

    def test_local_events_are_not_consumed_and_monitors_removed(self):
        import AppKit
        from yike_input import NativeKeyboard
        listener = NativeKeyboard(Mock(), Mock(), {})
        import yike_input
        from types import SimpleNamespace
        fake = SimpleNamespace(NSEvent=Mock(), NSEventMaskFlagsChanged=AppKit.NSEventMaskFlagsChanged, NSEventMaskKeyDown=AppKit.NSEventMaskKeyDown, NSEventMaskKeyUp=AppKit.NSEventMaskKeyUp, NSEventTypeKeyDown=AppKit.NSEventTypeKeyDown, NSEventTypeFlagsChanged=AppKit.NSEventTypeFlagsChanged)
        fake.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_.return_value = 'global'
        fake.NSEvent.addLocalMonitorForEventsMatchingMask_handler_.return_value = 'local'
        with patch.object(yike_input, 'AppKit', fake):
            self.assertTrue(listener.start())
            event = Mock()
            event.keyCode.return_value = 0
            event.type.return_value = AppKit.NSEventTypeKeyDown
            event.timestamp.return_value = 1.
            self.assertIs(listener.local_handler(event), event)
            self.assertIsNone(listener.global_handler(event))
            listener.stop()
            self.assertEqual(fake.NSEvent.removeMonitor_.call_count, 2)

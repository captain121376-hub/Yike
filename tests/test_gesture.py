import unittest
from yike_gesture import DoubleTap


class GestureTests(unittest.TestCase):
    def run_events(self, events):
        g = DoubleTap()
        return [g.event(k, down, {'ctrl'}, .4, now) for k, down, now in events]

    def test_two_complete_taps(self):
        self.assertEqual(self.run_events([('ctrl', True, 1), ('ctrl', False, 1.1), ('ctrl', True, 1.2), ('ctrl', False, 1.3)]), [False, False, False, True])

    def test_long_hold_repeat_and_chords(self):
        for events in [
            [('ctrl', True, 1), ('ctrl', True, 1.1), ('ctrl', False, 2)],
            [('shift', True, 1), ('ctrl', True, 1.1), ('ctrl', False, 1.2), ('ctrl', True, 1.3), ('ctrl', False, 1.4)],
            [('ctrl', True, 1), ('c', True, 1.1), ('c', False, 1.2), ('ctrl', False, 1.3)],
            [('ctrl', True, 1), ('ctrl', False, 1.1)],
        ]:
            self.assertFalse(any(self.run_events(events)))

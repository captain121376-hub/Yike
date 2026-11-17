"""Two complete modifier taps; physical repeats and chords never count."""
class DoubleTap:
    def __init__(self):
        self.reset()

    def reset(self):
        self.down = set()
        self.started = None
        self.previous = None
        self.chord = False

    def event(self, key, pressed, targets, interval, now):
        if pressed:
            if key in self.down:
                return False
            self.down.add(key)
            if key in targets and len(self.down) == 1:
                self.started, self.chord = now, False
            else:
                self.chord = True
                self.previous = None
            return False
        if key not in self.down:
            return False
        self.down.remove(key)
        if key not in targets:
            return False
        valid = self.started is not None and not self.chord and not self.down and now-self.started <= .35
        self.started = None
        if not valid:
            self.previous = None
            return False
        triggered = self.previous is not None and 0 <= now-self.previous <= interval
        self.previous = None if triggered else now
        return triggered

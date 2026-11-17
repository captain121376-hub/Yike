"""Native AppKit global/local input, shared physical-key state and deduplication."""
import AppKit

MODIFIERS = {59: ('ctrl', 1 << 18), 62: ('ctrl', 1 << 18),
             55: ('cmd', 1 << 20), 54: ('cmd', 1 << 20),
             58: ('option', 1 << 19), 61: ('option', 1 << 19),
             56: ('shift', 1 << 17), 60: ('shift', 1 << 17)}


class NativeKeyboard:
    def __init__(self, press, release, keys):
        self.press, self.release, self.keys = press, release, keys
        self.down = set()
        self.last = None
        self.monitors = []

    def handle(self, event):
        code, kind = int(event.keyCode()), int(event.type())
        signature = (float(event.timestamp()), code, kind)
        if signature == self.last:
            return event
        self.last = signature
        key = self.keys.get(code, ('key', code))
        if kind == AppKit.NSEventTypeFlagsChanged:
            modifier = MODIFIERS.get(code)
            if modifier is None:
                return event
            pressed = bool(int(event.modifierFlags()) & modifier[1]) and code not in self.down
        else:
            pressed = kind == AppKit.NSEventTypeKeyDown
        if pressed:
            if code in self.down:
                return event
            self.down.add(code)
            self.press(key)
        else:
            self.down.discard(code)
            self.release(key)
        return event

    def start(self):
        mask = (AppKit.NSEventMaskFlagsChanged | AppKit.NSEventMaskKeyDown | AppKit.NSEventMaskKeyUp)
        def global_handler(event):
            # AppKit's global handler is void; only the local handler returns an event.
            self.handle(event)
        self.global_handler = global_handler
        self.local_handler = lambda event: self.handle(event)
        self.monitors = [AppKit.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(mask, self.global_handler),
                         AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(mask, self.local_handler)]
        return all(token is not None for token in self.monitors)

    def stop(self):
        for token in self.monitors:
            if token is not None:
                AppKit.NSEvent.removeMonitor_(token)
        self.monitors = []
        self.down.clear()

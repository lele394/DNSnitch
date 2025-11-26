import logging
from collections import deque

class CircularLogHandler(logging.Handler):
    """
    Custom logging handler that stores logs in a memory deque.
    Thread-safety is handled by the parent logging.Handler class.
    """
    def __init__(self, capacity=1000):
        super().__init__()
        self.capacity = capacity
        self.buffer = deque(maxlen=capacity)
        # Initialize the lock used by the logging framework (RLock)
        self.createLock()

    def emit(self, record):
        """
        Called by logging.Handler.handle() which ALREADY holds self.lock.
        We do NOT need to lock again here.
        """
        try:
            msg = self.format(record)
            # Just append. The lock is held by the caller (handle).
            self.buffer.append((record.levelname, msg))
        except Exception:
            self.handleError(record)
# Global instance to be shared between main.py and ui.py
LOG_BUFFER = CircularLogHandler()
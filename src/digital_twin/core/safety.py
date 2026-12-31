from threading import RLock

class SafetyState:
    def __init__(self, safe_mode: bool = True, handover: bool = False):
        self._lock = RLock(); self.safe_mode = safe_mode; self.handover = handover
    def snapshot(self):
        with self._lock: return {"safe_mode": self.safe_mode, "handover_mode": self.handover}
    def set_safe_mode(self, enabled: bool):
        with self._lock: self.safe_mode = enabled
    def set_handover(self, enabled: bool):
        with self._lock: self.handover = enabled

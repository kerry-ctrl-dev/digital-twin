from pathlib import Path
import yaml

class PolicyDenied(PermissionError): pass

class AutonomyPolicy:
    def __init__(self, path: str):
        self.data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    def tier_for(self, action: str) -> int | None:
        for tier in (1, 2):
            if action in self.data["tiers"].get(tier, []): return tier
        if action in self.data["tiers"].get(3, []): return 3
        return None
    def check(self, action: str, safe_mode: bool = False) -> int:
        tier = self.tier_for(action)
        if tier is None: raise PolicyDenied("Unknown action is denied")
        if safe_mode and tier >= 2: raise PolicyDenied("Safe mode blocks external mutations")
        return tier

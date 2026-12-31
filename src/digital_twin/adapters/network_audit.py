from ipaddress import ip_network, ip_address
from pathlib import Path
import subprocess
import yaml


class NetworkAuditGuard:
    def __init__(self, allowlist_path="config/allowlist.yaml"):
        self.config = yaml.safe_load(Path(allowlist_path).read_text(encoding="utf-8"))["network_auditing"]

    def authorize(self, target: str):
        if not self.config.get("enabled"):
            raise PermissionError("Network auditing is disabled")
        entries = self.config.get("authorized_targets", [])
        for entry in entries:
            try:
                if ip_address(target) in ip_network(entry, strict=False):
                    return True
            except ValueError:
                if target.lower() == entry.lower():
                    return True
        raise PermissionError("Target is outside the explicit allowlist")

    def nmap_discovery(self, target: str):
        self.authorize(target)
        return subprocess.run(["nmap", "-sn", target], capture_output=True, text=True, check=False, timeout=120)

    def hydra_strength_check(self, target: str, args: list[str]):
        self.authorize(target)
        if not self.config.get("enabled"):
            raise PermissionError("Network auditing is disabled")
        raise NotImplementedError("Hydra execution requires a separately reviewed lab profile")

    @staticmethod
    def write_report(path: str, target: str, output: str):
        Path(path).write_text(f"# Network audit report\n\n- Target: `{target}`\n- Output:\n\n```text\n{output}\n```\n", encoding="utf-8")

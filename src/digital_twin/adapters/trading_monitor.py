class TradingLimitMonitor:
    """Read-only limit checks. Deliberately has no order methods or credentials."""
    def __init__(self, exposure_limit: float, daily_loss_limit: float):
        self.exposure_limit, self.daily_loss_limit = exposure_limit, daily_loss_limit

    def snapshot(self, exposure: float, daily_loss: float, api_status="mock"):
        return {"mode": "read_only", "api_status": api_status, "exposure": exposure, "daily_loss": daily_loss,
                "exposure_limit": self.exposure_limit, "daily_loss_limit": self.daily_loss_limit,
                "circuit_breaker": exposure >= self.exposure_limit or daily_loss >= self.daily_loss_limit}

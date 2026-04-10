import logging


class ContextFilter(logging.Filter):
    def __init__(self, account: str = "-") -> None:
        super().__init__()
        self.account = account

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "account"):
            record.account = self.account
        return True


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | account=%(account)s | %(name)s | %(message)s",
    )

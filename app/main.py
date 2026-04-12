from __future__ import annotations

import argparse
import asyncio

from app.config import load_accounts, load_platform_config, validate_accounts
from app.launcher import Launcher
from app.logging_config import configure_logging
from app.utils.signals import install_signal_handlers


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Twitch-compatible multi-account presence+chat runtime"
    )
    parser.add_argument("--accounts", default="accounts.json")
    parser.add_argument("--config", default="platform_config.yaml")
    return parser.parse_args()


async def amain() -> None:
    args = parse_args()
    config = load_platform_config(args.config)
    configure_logging(config.runtime.log_level)
    accounts = load_accounts(args.accounts)
    validate_accounts(accounts, config)

    stop_event = asyncio.Event()
    install_signal_handlers(stop_event)

    launcher = Launcher(config, accounts)
    await launcher.run(stop_event)


def main() -> None:
    asyncio.run(amain())


if __name__ == "__main__":
    main()

"""
CopyBot — Gate.io → Binance Futures Copy Trading Bot
=====================================================
Usage:
  python main.py --trader 1851 --mode demo
  python main.py --trader 1851 --mode live
  python main.py --trader 9999 --mode demo

While running:
  switch 9999    → hot-swap to a different trader instantly
  stats          → show full performance report
  stop           → graceful shutdown
"""

import argparse
from core.bot import CopyBot


def main():
    parser = argparse.ArgumentParser(
        description='Gate.io → Binance Futures Copy Trading Bot'
    )
    parser.add_argument(
        '--trader',
        type=str,
        default='1851',
        help='Gate.io lead trader ID (default: 1851)'
    )
    parser.add_argument(
        '--mode',
        type=str,
        choices=['demo', 'live'],
        default='demo',
        help='demo = Binance demo account | live = real money (default: demo)'
    )

    args = parser.parse_args()

    print(
        f"Starting CopyBot | Trader: {args.trader} | Mode: {args.mode.upper()}")

    bot = CopyBot(trader_id=args.trader, mode=args.mode)
    bot.start()


if __name__ == '__main__':
    main()

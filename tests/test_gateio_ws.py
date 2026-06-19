from exchange.gateio_ws import GateIOListener
import sys
import os
import asyncio
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# Counter to limit how many trades we print in the test
trade_count = 0
MAX_TRADES = 10  # Stop after seeing 10 trades


async def on_trade(trade):
    """
    This function is called every time a trade arrives from Gate.io.
    In the real bot, this is where signal detection happens.
    For now we just print what we receive.
    """
    global trade_count
    trade_count += 1

    contract = trade.get('contract', 'UNKNOWN')
    price = trade.get('price', '?')
    size = trade.get('size', 0)

    # Positive size = LONG, Negative size = SHORT
    direction = "LONG 🟢" if size > 0 else "SHORT 🔴"

    print(
        f"  [{trade_count}] {contract} | {direction} | size: {size} | price: {price}")

    # Stop after MAX_TRADES for the test
    if trade_count >= MAX_TRADES:
        print(f"\n✅ Received {MAX_TRADES} live trades from Gate.io.")
        print("✅ Phase 3 WebSocket connection works perfectly.")
        # Force exit after test is done
        os._exit(0)


def run_test():
    print("=" * 50)
    print("PHASE 3 — GATE.IO WEBSOCKET TEST")
    print("=" * 50)
    print("\nConnecting and waiting for live trades...")
    print("(Gate.io Futures trades 24/7 so this should be instant)\n")

    listener = GateIOListener(
        contracts=['BTC_USDT', 'ETH_USDT'],
        on_trade_callback=on_trade
    )

    listener.start()


run_test()

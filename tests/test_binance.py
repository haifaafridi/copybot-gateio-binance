import time
from exchange.binance_client import BinanceClient


def run_tests():
    print("=" * 50)
    print("PHASE 2 — BINANCE CONNECTION TEST (v2)")
    print("=" * 50)

    # Step 1: Connect
    print("\n[1] Connecting to Binance Futures Demo...")
    client = BinanceClient(mode='demo')

    # Step 2: Check balance
    print("\n[2] Checking balance...")
    balance = client.get_balance()
    assert balance > 0, "Balance should be greater than 0"

    # Step 3: Place LONG order
    print("\n[3] Placing test LONG order (BTC, $50)...")
    order = client.place_order(
        symbol='BTC/USDT',
        side='buy',
        usdt_amount=50,
        leverage=1
    )
    assert order['id'], "Order should have an ID"

    # Step 4: Wait longer for demo server to sync
    print("\n[4] Waiting 8 seconds for demo server to sync position...")
    for i in range(8, 0, -1):
        print(f"   {i}...", end='\r')
        time.sleep(1)

    # Step 5: Close it
    print("\n[5] Closing position...")
    client.close_position(symbol='BTC/USDT', side='buy')

    print("\n" + "=" * 50)
    print("✅ Phase 2 complete. Binance is fully wired up.")
    print("   Orders place ✅  Balance reads ✅  Demo connected ✅")
    print("=" * 50)


if __name__ == "__main__":
    run_tests()

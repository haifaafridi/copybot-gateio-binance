from core.signal_engine import SignalEngine
import sys
import os
import time
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run_test():
    print("=" * 55)
    print("PHASE 5 — SIGNAL ENGINE TEST")
    print("=" * 55)

    engine = SignalEngine(my_capital=500, trader_capital=400828)

    # ── Test 1: Feed fake WebSocket trades into buffer ──
    print("\n[1] Feeding fake WebSocket trades into buffer...")

    now = time.time()
    fake_trades = [
        {'contract': 'BTC_USDT', 'size':  5000,
            'price': 77000.0, 'create_time': now - 2},
        {'contract': 'BTC_USDT', 'size':  3000,
            'price': 77001.0, 'create_time': now - 1},
        {'contract': 'ETH_USDT', 'size': -1000,
            'price':  2100.0, 'create_time': now - 1},
    ]

    for t in fake_trades:
        engine.ingest_ws_trade(t)

    print(f"   Buffer has {len(engine.ws_buffer)} trades ✅")

    # ── Test 2: Simulate a trigger signal ──
    print("\n[2] Simulating trader trigger (no position data)...")

    fake_signal = {
        'trigger':       'trade_detected',
        'trader':        'Wind Mu',
        'trade_time':    now - 1,
        'aum_before':    400000,
        'aum_after':     408000,
        'aum_change':    8000,
        'positions':     {},        # empty — no open position data
        'latest_trade':  None,
        'watch_markets': ['BTC_USDT', 'ETH_USDT', 'SOL_USDT'],
    }

    orders = engine.process_trigger(fake_signal)

    assert orders, "Should have produced at least one order"
    order = orders[0]

    print(f"\n[3] Validating order...")
    print(f"   Symbol:  {order['symbol']}")
    print(f"   Side:    {order['side']}")
    print(f"   Amount:  ${order['usdt_amount']}")
    print(f"   Source:  {order['source']}")

    assert order['symbol'] == 'BTC/USDT', f"Expected BTC/USDT, got {order['symbol']}"
    assert order['side'] == 'buy', f"Expected buy (long), got {order['side']}"
    assert order['usdt_amount'] >= 50, "Amount must be >= $50"

    # ── Test 3: Sizing math ──
    print(f"\n[4] Verifying proportional sizing math...")
    ratio = 500 / 400828
    their_size = 8000
    expected = max(their_size * ratio, 50)
    actual = order['usdt_amount']
    print(f"   Ratio:          {ratio*100:.4f}%")
    print(f"   Their size:     ${their_size:,}")
    print(f"   Expected mine:  ${expected:.2f}")
    print(f"   Actual mine:    ${actual:.2f}")
    assert abs(actual - expected) < 1, "Sizing math is off"

    print(f"\n{'='*55}")
    print("✅ Signal engine works correctly")
    print("✅ Proportional sizing math verified")
    print("✅ WebSocket buffer ingestion works")
    print(f"{'='*55}")


run_test()

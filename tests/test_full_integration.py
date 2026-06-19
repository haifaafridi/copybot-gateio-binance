from config.settings import LEAD_TRADER_ID, MY_CAPITAL, WATCH_CONTRACTS, POLL_INTERVAL_SECONDS
from core.signal_engine import SignalEngine
from exchange.trader_monitor import TraderMonitor
from exchange.gateio_ws import GateIOListener
from exchange.binance_client import BinanceClient
import sys
import os
import time
import threading
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run_test():
    print("=" * 55)
    print("  PHASE 5 — FULL INTEGRATION TEST")
    print("  (demo mode — no real money)")
    print("=" * 55)

    # ── Step 1: Binance ──────────────────────────────────
    print("\n[1] Connecting to Binance Demo...")
    binance = BinanceClient(mode='demo')
    balance = binance.get_balance()
    print(f"    Balance confirmed: ${balance:,.2f} USDT")

    # ── Step 2: Trader Monitor ───────────────────────────
    print("\n[2] Loading trader profile...")
    monitor = TraderMonitor(user_id=LEAD_TRADER_ID)
    if not monitor.initialize():
        print("❌ Trader load failed.")
        return
    trader_capital = monitor.trader_capital

    # ── Step 3: Signal Engine ────────────────────────────
    print("\n[3] Initializing signal engine...")
    engine = SignalEngine(
        my_capital=balance,
        trader_capital=trader_capital,
    )

    # ── Step 4: WebSocket ────────────────────────────────
    print("\n[4] Starting Gate.io WebSocket...")

    async def on_ws_trade(trade):
        engine.ingest_ws_trade(trade)

    ws = GateIOListener(
        contracts=WATCH_CONTRACTS,
        on_trade_callback=on_ws_trade,
    )
    ws_thread = threading.Thread(target=ws.start, daemon=True)
    ws_thread.start()
    time.sleep(2)   # let WebSocket connect and buffer fill
    print(f"    WebSocket live. Buffer: {len(engine.ws_buffer)} trades so far")

    # ── Step 5: Poll loop ────────────────────────────────
    print("\n[5] Entering poll loop (runs until you press Ctrl+C)...")
    print(f"    Polling every {POLL_INTERVAL_SECONDS}s")
    print(f"    Watching: {', '.join(WATCH_CONTRACTS)}")
    print("\n" + "=" * 55)
    print("  LIVE — waiting for Wind Mu to trade...")
    print("  Press Ctrl+C to stop")
    print("=" * 55 + "\n")

    poll_count = 0
    signal_count = 0
    order_count = 0

    try:
        while True:
            poll_count += 1
            signal = monitor.poll_once()

            if signal:
                signal_count += 1
                print(
                    f"\n🚨 SIGNAL #{signal_count} detected on poll #{poll_count}")
                print(
                    f"   Trade time: {time.strftime('%H:%M:%S', time.localtime(signal['trade_time']))}")
                print(f"   AUM shift:  ${signal['aum_change']:+,.2f}")
                print(
                    f"   Buffer:     {len(engine.ws_buffer)} trades available")

                orders = engine.process_trigger(signal)

                if orders:
                    for order in orders:
                        print(
                            f"\n🔥 EXECUTING: {order['side'].upper()} {order['symbol']} ${order['usdt_amount']}")
                        try:
                            result = binance.place_order(
                                symbol=order['symbol'],
                                side=order['side'],
                                usdt_amount=order['usdt_amount'],
                                leverage=1,
                            )
                            order_count += 1
                            print(
                                f"✅ ORDER #{order_count} LIVE | ID: {result['id']}")
                        except Exception as e:
                            print(f"❌ Order failed: {e}")
                else:
                    print("   ⚠️  Signal detected but no actionable order built")

            else:
                ts = time.strftime('%H:%M:%S')
                buf = len(engine.ws_buffer)
                print(
                    f"  [{ts}] Poll #{poll_count:>4} | buffer: {buf:>3} trades | signals: {signal_count}", end='\r')

            time.sleep(POLL_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print(f"\n\n{'='*55}")
        print(f"🛑 Bot stopped.")
        print(f"   Total polls:   {poll_count}")
        print(f"   Signals seen:  {signal_count}")
        print(f"   Orders fired:  {order_count}")
        print(f"{'='*55}")


run_test()

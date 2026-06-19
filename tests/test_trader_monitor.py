import time
from exchange.trader_monitor import TraderMonitor
from config.settings import LEAD_TRADER_ID


def run_test():
    print("=" * 55)
    print("PHASE 4 — TRADER MONITOR TEST (v2)")
    print("=" * 55)
    print(f"Target trader ID: {LEAD_TRADER_ID}\n")

    monitor = TraderMonitor()

    # Step 1: Initialize and show trader profile
    if not monitor.initialize():
        print("❌ Initialization failed. Check trader ID.")
        return

    # Step 2: Poll for 60 seconds watching for changes
    print("\n" + "-" * 55)
    print("Polling every 3 seconds for 60 seconds...")
    print("(If the trader makes a move you'll see a signal)\n")

    start = time.time()
    poll_count = 0

    while time.time() - start < 60:
        poll_count += 1
        signal = monitor.poll_once()

        if signal:
            print(f"\n✅ Signal captured on poll #{poll_count}:")
            for k, v in signal.items():
                print(f"   {k}: {v}")
        else:
            elapsed = int(time.time() - start)
            print(
                f"   Poll #{poll_count} — no change ({elapsed}s elapsed)", end='\r')

        time.sleep(3)

    print(f"\n\n{'='*55}")
    print(f"✅ Polling complete. {poll_count} polls in 60 seconds.")
    print(f"   Trader profile loaded ✅")
    print(f"   Change detection ready ✅")
    print(f"   AUM for sizing: ${monitor.trader_capital:,.2f}")
    print(f"{'='*55}")


if __name__ == "__main__":
    run_test()

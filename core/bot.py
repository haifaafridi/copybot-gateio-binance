from core.logger import log
import asyncio
import time
import threading
import argparse
from exchange.binance_client import BinanceClient
from exchange.gateio_ws import GateIOListener
from exchange.trader_monitor import TraderMonitor
from core.signal_engine import SignalEngine
from config.settings import (
    MY_CAPITAL,
    POLL_INTERVAL_SECONDS,
)


class CopyBot:
    """
    Full copy trading bot with:
    - Live trader switching via CLI
    - Auto contract detection on switch
    - Latency tracking and stats display
    """

    def __init__(self, trader_id, mode='demo'):
        self.trader_id = str(trader_id)
        self.mode = mode
        self.running = False

        # Components
        self.binance = None
        self.monitor = None
        self.engine = None
        self.ws = None
        self.ws_thread = None

        # Stats
        self.stats = {
            'start_time':     None,
            'polls':          0,
            'signals':        0,
            'orders_fired':   0,
            'orders_failed':  0,
            'latencies':      [],   # ms between detection and execution
        }

    # ------------------------------------------------------------------ #
    #  Startup
    # ------------------------------------------------------------------ #

    def start(self):
        print("=" * 60)
        print("  COPYBOT — Gate.io → Binance Futures")
        print("=" * 60)

        # Binance
        print(f"\n[1] Connecting to Binance ({self.mode.upper()})...")
        self.binance = BinanceClient(mode=self.mode)
        balance = self.binance.get_balance()

        # Trader
        print(f"\n[2] Loading trader {self.trader_id}...")
        self._load_trader(self.trader_id, balance)

        # WebSocket
        print(f"\n[3] Starting WebSocket...")
        contracts = self.monitor.fetch_top_contracts(top_n=3)
        self._start_websocket(contracts)
        time.sleep(2)

        # Go
        self.stats['start_time'] = time.time()
        self.running = True
        print(f"\n{'='*60}")
        print(
            f"  BOT LIVE | Trader: {self.monitor.trader_name} | Mode: {self.mode.upper()}")
        print(f"  Watching: {', '.join(contracts)}")
        print(f"  Ctrl+C to stop | Type 'trader <trader_id>' to change trader")
        print(f"{'='*60}\n")

        # Start CLI input thread (for live switching)
        input_thread = threading.Thread(target=self._cli_listener, daemon=True)
        input_thread.start()

        self._poll_loop()

    def _load_trader(self, trader_id, balance=None):
        """Loads a trader profile and initializes/updates signal engine"""
        self.monitor = TraderMonitor(user_id=trader_id)
        if not self.monitor.initialize():
            raise RuntimeError(f"Failed to load trader {trader_id}")

        capital = balance or (self.binance.get_balance()
                              if self.binance else MY_CAPITAL)

        if self.engine is None:
            self.engine = SignalEngine(
                my_capital=capital,
                trader_capital=self.monitor.trader_capital,
            )
        else:
            # Update ratio for new trader
            self.engine.update_ratio(self.monitor.trader_capital)
            print(f"   ✅ Ratio updated: {self.engine.ratio*100:.4f}%")

    def _start_websocket(self, contracts):
        """Starts or restarts the WebSocket with new contracts"""

        # Stop existing WebSocket if running
        if self.ws:
            self.ws.stop()
            time.sleep(1)

        async def on_trade(trade):
            if self.engine:
                self.engine.ingest_ws_trade(trade)

        self.ws = GateIOListener(
            contracts=contracts,
            on_trade_callback=on_trade,
        )
        self.ws_thread = threading.Thread(target=self.ws.start, daemon=True)
        self.ws_thread.start()
        print(f"   WebSocket started for: {contracts}")

    # ------------------------------------------------------------------ #
    #  Main poll loop
    # ------------------------------------------------------------------ #

    def _poll_loop(self):
        while self.running:
            try:
                self.stats['polls'] += 1
                signal = self.monitor.poll_once()

                if signal:
                    self.stats['signals'] += 1
                    self._handle_signal(signal)
                else:
                    self._print_status()

                time.sleep(POLL_INTERVAL_SECONDS)

            except KeyboardInterrupt:
                self._shutdown()
                break
            except Exception as e:
                print(f"\n❌ Poll error: {e}")
                time.sleep(5)

    def _handle_signal(self, signal):
        """Processes a signal and fires the order, tracking latency"""
        detect_time = time.time()

        log.info(f"{'─'*55}")
        log.info(
            f"SIGNAL #{self.stats['signals']} | {time.strftime('%H:%M:%S')}")
        log.info(
            f"Trader: {signal['trader']} | AUM shift: ${signal['aum_change']:+,.0f}")

        orders = self.engine.process_trigger(signal)

        if not orders:
            log.warning("No actionable order from this signal")
            return

        for order in orders:
            try:
                result = self.binance.place_order(
                    symbol=order['symbol'],
                    side=order['side'],
                    usdt_amount=order['usdt_amount'],
                    leverage=1,
                )
                exec_time = time.time()
                latency_ms = round((exec_time - detect_time) * 1000)
                self.stats['latencies'].append(latency_ms)
                self.stats['orders_fired'] += 1

                log.info(f"ORDER EXECUTED | ID: {result['id']} | "
                         f"{order['side'].upper()} {order['symbol']} "
                         f"${order['usdt_amount']} | Latency: {latency_ms}ms")

            except Exception as e:
                self.stats['orders_failed'] += 1
                log.error(f"ORDER FAILED: {e}")

        log.info(f"{'─'*55}")

    def _poll_loop(self):
        """Main loop"""
        while self.running:
            try:
                self.stats['polls'] += 1
                signal = self.monitor.poll_once()

                if signal:
                    self.stats['signals'] += 1
                    self._handle_signal(signal)
                else:
                    self._print_status()

                time.sleep(POLL_INTERVAL_SECONDS)

            except KeyboardInterrupt:
                self._shutdown()
                break
            except Exception as e:
                log.error(f"Poll error: {e}")
                time.sleep(5)

    # ------------------------------------------------------------------ #
    #  Live status line
    # ------------------------------------------------------------------ #

    def _print_status(self):
        uptime = int(time.time() - self.stats['start_time'])
        hrs = uptime // 3600
        mins = (uptime % 3600) // 60
        secs = uptime % 60
        buf = len(self.engine.ws_buffer) if self.engine else 0
        lats = self.stats['latencies']
        avg_lat = f"{sum(lats)//len(lats)}ms" if lats else "—"

        print(
            f"  [{time.strftime('%H:%M:%S')}] "
            f"up {hrs:02d}:{mins:02d}:{secs:02d} | "
            f"polls: {self.stats['polls']:>5} | "
            f"signals: {self.stats['signals']} | "
            f"orders: {self.stats['orders_fired']} | "
            f"buf: {buf:>3} | "
            f"avg_lat: {avg_lat}",
            end='\r'
        )

    # ------------------------------------------------------------------ #
    #  Live trader switching
    # ------------------------------------------------------------------ #

    def _cli_listener(self):
        """
        Runs in background thread.
        Listens for commands while bot is running.

        Commands (type while bot is running):
          trader <id>   → switch to a new lead trader
          stats         → show full performance report
          stop          → shut down the bot
          help          → list commands
        """
        while self.running:
            try:
                cmd = input().strip().lower()

                if cmd.startswith('trader '):
                    new_id = cmd.split(' ')[1].strip()
                    self.switch_trader(new_id)

                elif cmd == 'stats':
                    self._print_full_stats()

                elif cmd in ('stop', 'quit', 'exit'):
                    self._shutdown()

                elif cmd == 'help':
                    print("\n  Commands (type while bot is running):")
                    print("  trader <id>   — switch to a new lead trader")
                    print("  stats         — show full performance report")
                    print("  stop          — graceful shutdown\n")

            except EOFError:
                break
            except Exception:
                pass

    def switch_trader(self, new_trader_id):
        """
        Hot-swaps the lead trader without restarting the bot.
        Automatically detects their top contracts and updates WebSocket.
        """
        print(f"\n🔄 SWITCHING TRADER → {new_trader_id}")

        old_name = self.monitor.trader_name if self.monitor else "none"

        # Load new trader profile
        try:
            self._load_trader(new_trader_id)
        except RuntimeError as e:
            print(f"❌ Switch failed: {e}")
            return

        # Auto-detect their top contracts
        new_contracts = self.monitor.fetch_top_contracts(top_n=3)

        # Restart WebSocket for new contracts
        self._start_websocket(new_contracts)
        time.sleep(1)

        print(f"✅ Switched: {old_name} → {self.monitor.trader_name}")
        print(f"   New contracts: {new_contracts}")
        print(f"   New ratio:     {self.engine.ratio*100:.4f}%\n")

    # ------------------------------------------------------------------ #
    #  Stats + shutdown
    # ------------------------------------------------------------------ #

    def _print_full_stats(self):
        lats = self.stats['latencies']
        uptime = int(time.time() - self.stats['start_time'])

        print(f"\n{'='*60}")
        print(f"  PERFORMANCE STATS")
        print(f"{'='*60}")
        print(
            f"  Uptime:          {uptime//3600:02d}h {(uptime % 3600)//60:02d}m {uptime % 60:02d}s")
        print(f"  Total polls:     {self.stats['polls']}")
        print(f"  Signals caught:  {self.stats['signals']}")
        print(f"  Orders fired:    {self.stats['orders_fired']}")
        print(f"  Orders failed:   {self.stats['orders_failed']}")

        if lats:
            print(f"  Avg latency:     {sum(lats)//len(lats)}ms")
            print(f"  Min latency:     {min(lats)}ms")
            print(f"  Max latency:     {max(lats)}ms")
        else:
            print(f"  Latency:         no orders yet")

        print(
            f"  Current trader:  {self.monitor.trader_name} (ID: {self.monitor.user_id})")
        print(f"  Trader AUM:      ${self.monitor.trader_capital:,.2f}")
        print(f"  Sizing ratio:    {self.engine.ratio*100:.4f}%")
        print(f"{'='*60}\n")

    def _shutdown(self):
        print(f"\n\n🛑 Shutting down...")
        self.running = False
        if self.ws:
            self.ws.stop()
        self._print_full_stats()

    def _shutdown(self):
        print(f"\n\n🛑 Shutting down...")
        self.running = False
        if self.ws:
            self.ws.stop()
        self._print_full_stats()
        log.info(f"Bot shutdown | Polls: {self.stats['polls']} | "
                 f"Signals: {self.stats['signals']} | "
                 f"Orders: {self.stats['orders_fired']}")

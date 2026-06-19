import time


class SignalEngine:
    """
    Combines the trader monitor trigger with the WebSocket trade buffer
    to produce actionable Binance orders.

    Flow:
      1. WebSocket feeds trades into a rolling buffer (last 10 seconds)
      2. When monitor detects last_trade_time change, we search the buffer
      3. Matching trade → calculate proportional size → emit order
    """

    def __init__(self, my_capital, trader_capital):
        """
        my_capital     → your Binance futures balance in USD
        trader_capital → lead trader's AUM from Gate.io
        """
        self.my_capital = my_capital
        self.trader_capital = trader_capital
        self.ratio = my_capital / trader_capital

        # Rolling buffer: stores last 10 seconds of WebSocket trades
        # Each entry: { contract, size, price, timestamp }
        self.ws_buffer = []
        self.BUFFER_WINDOW = 10    # seconds to keep trades in buffer

        print(f"⚙️  Signal engine initialized")
        print(f"   My capital:      ${my_capital:,.2f}")
        print(f"   Trader capital:  ${trader_capital:,.2f}")
        print(f"   Sizing ratio:    {self.ratio*100:.4f}%")

    def update_ratio(self, new_trader_capital):
        """Call this when trader's AUM changes (it does fluctuate)"""
        self.trader_capital = new_trader_capital
        self.ratio = self.my_capital / new_trader_capital

    # ------------------------------------------------------------------ #
    #  WebSocket buffer management
    # ------------------------------------------------------------------ #

    def ingest_ws_trade(self, trade):
        """
        Called by the WebSocket listener for every incoming trade.
        Adds to buffer and prunes old entries.

        trade format from Gate.io:
        { contract, size, price, create_time }
        """
        entry = {
            'contract':   trade.get('contract'),
            'size':       float(trade.get('size', 0)),
            'price':      float(trade.get('price', 0)),
            'timestamp':  trade.get('create_time', time.time()),
            'received_at': time.time(),
        }
        self.ws_buffer.append(entry)
        self._prune_buffer()

    def _prune_buffer(self):
        """Remove trades older than BUFFER_WINDOW seconds"""
        cutoff = time.time() - self.BUFFER_WINDOW
        self.ws_buffer = [
            t for t in self.ws_buffer if t['received_at'] > cutoff]

    # ------------------------------------------------------------------ #
    #  Signal generation
    # ------------------------------------------------------------------ #

    def process_trigger(self, signal):
        """
        Processes a trigger signal into Binance orders.

        Priority:
          1. new_orders  — exact trade data from history endpoint (best)
          2. positions   — current open positions
          3. ws_buffer   — WebSocket trade stream (fallback)
        """
        if signal is None:
            return None

        new_orders = signal.get('new_orders', [])
        positions = signal.get('positions', {})
        watch_markets = signal.get('watch_markets', [])
        aum_change = signal.get('aum_change', 0)

        print(f"\n⚡ Processing trigger at {time.strftime('%H:%M:%S')}")
        print(f"   AUM change:  ${aum_change:+,.2f}")
        print(f"   New orders:  {len(new_orders)}")
        print(f"   Positions:   {len(positions)}")
        print(f"   WS buffer:   {len(self.ws_buffer)} trades")

        # ── Priority 1: Use exact order history data ──────────────────
        if new_orders:
            orders = []
            seen = set()   # deduplicate same market/side combos

            for o in new_orders:
                market = o.get('market', '')
                side = o.get('side', '')
                vol = o.get('volume', 0)
                price = o.get('price', 0)

                # Skip tiny/zero orders
                if abs(vol) < 0.001:
                    continue

                # Convert Gate.io market to Binance symbol
                binance_symbol = market.replace('_', '/')

                # Determine direction
                # Gate.io side field: 'buy'=long open or short close
                #                     'sell'=short open or long close
                # Volume sign confirms: positive=long, negative=short
                if vol > 0:
                    binance_side = 'buy'
                else:
                    binance_side = 'sell'

                key = f"{binance_symbol}_{binance_side}"
                if key in seen:
                    continue
                seen.add(key)

                # Calculate their USD notional: volume × price
                their_usd = abs(vol) * price
                if their_usd < 1:
                    their_usd = abs(aum_change) or 1000

                order = self._build_order(
                    symbol=binance_symbol,
                    side=binance_side,
                    their_size_usd=their_usd,
                    source='order_history',
                )
                if order:
                    orders.append(order)

            if orders:
                return orders

        # ── Priority 2: Position snapshot ────────────────────────────
        if positions:
            orders = []
            for contract, pos in positions.items():
                binance_symbol = contract.replace('_', '/')
                order = self._build_order(
                    symbol=binance_symbol,
                    side='buy' if pos['side'] == 'LONG' else 'sell',
                    their_size_usd=abs(pos['size']),
                    source='position_data',
                )
                if order:
                    orders.append(order)
            if orders:
                return orders

        # ── Priority 3: WebSocket buffer fallback ─────────────────────
        trade_time = signal.get('trade_time', 0)
        matching = self._search_buffer(watch_markets, trade_time, window=5)

        if matching:
            from collections import defaultdict
            groups = defaultdict(float)
            sides = {}
            for t in matching:
                key = t['contract']
                groups[key] += abs(t['size'])
                sides[key] = 'buy' if t['size'] > 0 else 'sell'

            top_contract = max(groups, key=groups.get)
            binance_symbol = top_contract.replace('_', '/')
            order = self._build_order(
                symbol=binance_symbol,
                side=sides[top_contract],
                their_size_usd=groups[top_contract],
                source='websocket_buffer',
            )
            if order:
                return [order]

        print(f"   ⚠️  Could not determine trade details")
        return None

    def _search_buffer(self, watch_markets, trade_time, window=5):
        """Find WS trades on watched contracts within `window` seconds of trade_time"""
        # trade_time is a unix timestamp in seconds
        # ws_buffer received_at is also unix seconds
        cutoff_low = trade_time - window
        cutoff_high = trade_time + window

        matches = []
        for t in self.ws_buffer:
            if t['contract'] in watch_markets:
                ts = t['timestamp']
                # Gate.io create_time can be in ms or seconds
                if ts > 1e12:
                    ts = ts / 1000
                if cutoff_low <= ts <= cutoff_high:
                    matches.append(t)

        return matches

    def _build_order(self, symbol, side, their_size_usd, source):
        """
        Calculates proportional size and builds the Binance order dict.

        their_size_usd → the notional USD value of the trader's position
        """
        my_size_usd = their_size_usd * self.ratio

        # Enforce Binance $50 minimum
        MIN_NOTIONAL = 50.0
        if my_size_usd < MIN_NOTIONAL:
            print(
                f"   ⚠️  Calculated size ${my_size_usd:.2f} below $50 minimum")
            print(f"       Bumping to $50 minimum")
            my_size_usd = MIN_NOTIONAL

        order = {
            'symbol':          symbol,
            'side':            side,
            'usdt_amount':     round(my_size_usd, 2),
            'their_size_usd':  their_size_usd,
            'ratio':           self.ratio,
            'source':          source,
            'generated_at':    time.time(),
        }

        print(f"\n   📦 Order built:")
        print(f"      Symbol:      {symbol}")
        print(
            f"      Side:        {side.upper()} ({'LONG' if side == 'buy' else 'SHORT'})")
        print(f"      Their size:  ${their_size_usd:,.2f}")
        print(
            f"      Your size:   ${my_size_usd:,.2f}  (ratio: {self.ratio*100:.4f}%)")
        print(f"      Source:      {source}")

        return order

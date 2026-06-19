import ccxt
import os
from dotenv import load_dotenv

load_dotenv("config/.env")


class BinanceClient:
    """
    Handles all Binance Futures communication.
    Supports demo and live modes.
    """

    def __init__(self, mode='demo'):
        self.mode = mode

        self.client = ccxt.binanceusdm({
            'apiKey': os.getenv('BINANCE_API_KEY'),
            'secret': os.getenv('BINANCE_API_SECRET'),
            'options': {
                'defaultType': 'future',
                'fetchCurrencies': False,
                'adjustForTimeDifference': True,
            }
        })

        if mode == 'demo':
            # Binance Demo Trading — uses demo API keys from demo-fapi.binance.com
            self.client.urls['api'] = {
                **self.client.urls['api'],
                'fapiPublic':    'https://demo-fapi.binance.com/fapi/v1',
                'fapiPrivate':   'https://demo-fapi.binance.com/fapi/v1',
                'fapiPublicV2':  'https://demo-fapi.binance.com/fapi/v2',
                'fapiPrivateV2': 'https://demo-fapi.binance.com/fapi/v2',
                'fapiPrivateV3': 'https://demo-fapi.binance.com/fapi/v3',
            }
            print("⚠️  Running in DEMO mode — fake money, real API")
        elif mode == 'live':
            print("🔴 Running in LIVE mode — real money")
        else:
            raise ValueError("mode must be 'demo' or 'live'")

        self.client.load_markets()
        print("✅ Connected to Binance Futures")

    def get_balance(self):
        """Returns available USDT balance"""
        balance = self.client.fetch_balance()
        usdt = balance['USDT']['free']
        print(f"💰 Available balance: {usdt} USDT")
        return float(usdt)

    def normalize_symbol(self, raw_symbol):
        """
        Converts any symbol format to valid Binance Futures symbol.

        Input examples:  'ETH_USDT', 'ETH/USDT', 'ETHUSDT'
        Output:          'ETH/USDT:USDT'  (ccxt perpetual format)
        """
        symbol = raw_symbol.strip().upper()
        symbol = symbol.replace('_', '/')

        if '/' in symbol:
            base = symbol.split('/')[0]
        else:
            base = symbol.replace('USDT', '')

        candidates = [
            f"{base}/USDT:USDT",   # ccxt perpetual format (preferred)
            f"{base}/USDT",         # spot-style format
        ]

        for candidate in candidates:
            if candidate in self.client.markets:
                return candidate

        return f"{base}/USDT:USDT"

    def place_order(self, symbol, side, usdt_amount, leverage=1):
        """
        Places a market order on Binance Futures.

        symbol      -> any format: 'ETH_USDT', 'ETH/USDT', etc.
        side        -> 'buy' (LONG) or 'sell' (SHORT)
        usdt_amount -> USD value to trade
        leverage    -> default 1x
        """
        symbol = self.normalize_symbol(symbol)

        try:
            self.client.set_leverage(leverage, symbol)
        except Exception as e:
            print(f"   ⚠️  Could not set leverage: {e}")

        ticker = self.client.fetch_ticker(symbol)
        price = ticker['last']
        print(f"   Symbol:        {symbol}")
        print(f"   Current price: ${price:,.4f}")
        print(f"   Requested:     ${usdt_amount}")

        raw_qty = usdt_amount / price
        qty = float(self.client.amount_to_precision(symbol, raw_qty))
        actual = qty * price

        # Enforce $50 minimum notional
        MIN_NOTIONAL = 50.0
        if actual < MIN_NOTIONAL:
            market = self.client.market(symbol)
            step_size = float(market['precision']['amount'])
            while qty * price < MIN_NOTIONAL:
                qty += step_size
            qty = float(self.client.amount_to_precision(symbol, qty))
            actual = qty * price
            print(f"   Adjusted up to meet $50 minimum")

        print(f"   Quantity:      {qty} (approx ${actual:.2f})")

        order = self.client.create_order(
            symbol=symbol,
            type='market',
            side=side,
            amount=qty,
        )

        print(
            f"✅ Order placed | ID: {order['id']} | Status: {order['status']}")
        return order

    def close_position(self, symbol, side):
        """Closes an open position"""
        symbol = self.normalize_symbol(symbol)
        positions = self.client.fetch_positions(
            symbols=[symbol],
            params={"symbol": symbol.replace("/", "").replace(":USDT", "")}
        )

        open_pos = [p for p in positions if float(p.get('contracts', 0)) != 0]

        if not open_pos:
            print(f"⚠️  No open position found for {symbol}")
            return None

        for pos in open_pos:
            size = abs(float(pos['contracts']))
            close_side = 'sell' if pos['side'] == 'long' else 'buy'

            print(f"📤 Closing {pos['side'].upper()} | {size} {symbol}")

            order = self.client.create_order(
                symbol=symbol,
                type='market',
                side=close_side,
                amount=size,
                params={'reduceOnly': True}
            )
            print(f"✅ Closed | ID: {order['id']}")
            return order

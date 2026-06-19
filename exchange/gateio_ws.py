import asyncio
import json
import websockets
import time

# Gate.io Futures WebSocket endpoint
GATEIO_WS_URL = "wss://fx-ws.gateio.ws/v4/ws/usdt"


class GateIOListener:
    """
    Opens a live WebSocket connection to Gate.io Futures.
    Streams all trades in real time.
    Calls your callback function the instant a trade arrives.
    """

    def __init__(self, contracts, on_trade_callback):
        """
        contracts         → list of contracts to watch, e.g. ['BTC_USDT', 'ETH_USDT']
        on_trade_callback → function to call when a trade is detected
        """
        self.contracts = contracts
        self.on_trade = on_trade_callback
        self.running = False

    def _build_subscribe_message(self):
        """
        Builds the subscription message Gate.io expects.
        We subscribe to the futures.trades channel for our contracts.
        """
        return {
            "time": int(time.time()),
            "channel": "futures.trades",
            "event": "subscribe",
            "payload": self.contracts
        }

    async def _listen(self):
        """
        Main loop — connects to Gate.io and listens forever.
        Auto-reconnects if connection drops.
        """
        print(f"🔌 Connecting to Gate.io WebSocket...")
        print(f"   Watching contracts: {self.contracts}")

        while self.running:
            try:
                async with websockets.connect(GATEIO_WS_URL) as ws:
                    print("✅ Connected to Gate.io WebSocket")

                    # Send subscription request
                    sub_msg = self._build_subscribe_message()
                    await ws.send(json.dumps(sub_msg))
                    print(f"📡 Subscribed to: {self.contracts}")

                    # Listen for messages forever
                    async for raw_message in ws:
                        await self._handle_message(raw_message)

            except websockets.exceptions.ConnectionClosed as e:
                print(f"⚠️  Connection closed: {e}. Reconnecting in 2s...")
                await asyncio.sleep(2)

            except Exception as e:
                print(f"❌ Error: {e}. Reconnecting in 2s...")
                await asyncio.sleep(2)

    async def _handle_message(self, raw_message):
        """
        Processes each message from Gate.io.
        Filters out noise (pings, subscription confirms).
        Calls the callback only for real trade events.
        """
        try:
            msg = json.loads(raw_message)

            # Gate.io sends pings — ignore them
            if msg.get('event') == 'ping' or msg.get('channel') == 'futures.ping':
                return

            # Subscription confirmation — just log it
            if msg.get('event') == 'subscribe':
                print(f"✅ Subscription confirmed: {msg.get('channel')}")
                return

            # Actual trade data
            if msg.get('channel') == 'futures.trades' and msg.get('event') == 'update':
                trades = msg.get('result', [])
                for trade in trades:
                    await self.on_trade(trade)

        except json.JSONDecodeError:
            pass  # Ignore malformed messages

    def start(self):
        """Starts the WebSocket listener (blocking)"""
        self.running = True
        asyncio.run(self._listen())

    def stop(self):
        """Stops the listener"""
        self.running = False

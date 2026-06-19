import requests
import time
import os
from dotenv import load_dotenv
from config.settings import LEAD_TRADER_ID
from exchange.gateio_auth import GateIOAuth

load_dotenv("config/.env")

DETAIL_URL = "https://www.gate.com/api/copytrade/copy_trading/trader/detail/{leader_id}?sub_website_id=0&leaderId={leader_id}"
POSITIONS_URL = "https://www.gate.com/api/copytrade/copy_trading/trader/positions/{leader_id}?sub_website_id=0&leaderId={leader_id}"


class TraderMonitor:
    """
    Monitors a Gate.io lead trader.
    Automatically handles login and cookie refresh — no manual cookie copying needed.
    """

    def __init__(self, user_id=None):
        self.user_id = str(user_id or LEAD_TRADER_ID)
        self.auth = GateIOAuth()        # handles login automatically
        self.session = requests.Session()

        # Add retry logic for DNS drops
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        retry = Retry(
            total=3,
            backoff_factor=1,
            allowed_methods=["GET"],
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

        # Tracked state
        self.last_trade_time = None
        self.last_order_time = 0
        self.last_aum = None
        self.trader_capital = None
        self.trader_name = None
        self.active_markets = []
        self.initialized = False

    # ------------------------------------------------------------------ #
    #  Fetchers
    # ------------------------------------------------------------------ #

    def _get(self, url):
        """
        Single reusable GET.
        On 403: auto-refreshes Gate.io session and retries once.
        """
        try:
            headers = self.auth.get_headers()
            self.session.headers.update(headers)

            r = self.session.get(url, timeout=10)

            # 403 = session expired → refresh and retry once
            if r.status_code == 403:
                print("⚠️  403 detected — refreshing Gate.io session...")
                self.auth.refresh()
                self.session.headers.update(self.auth.get_headers())
                r = self.session.get(url, timeout=10)

            r.raise_for_status()

            if not r.text or not r.text.strip():
                return None

            data = r.json()
            if isinstance(data, dict) and data.get('code') not in (None, 200):
                print(
                    f"⚠️  API code {data.get('code')}: {data.get('message')}")
                return None

            return data

        except requests.exceptions.ConnectionError:
            return None   # DNS drop — silent, retried by adapter

        except requests.exceptions.Timeout:
            return None   # timeout — silent

        except Exception as e:
            err = str(e)
            if 'Expecting value' not in err and 'timeout' not in err.lower():
                print(f"⚠️  Request error: {e}")
            return None

    def fetch_detail(self):
        return self._get(DETAIL_URL.format(leader_id=self.user_id))

    def fetch_positions(self):
        return self._get(POSITIONS_URL.format(leader_id=self.user_id))

    def fetch_latest_orders(self, page_size=5):
        url = (
            f"https://www.gate.com/apiw/v2/copy/leader/history_order_list"
            f"?sub_website_id=0&leader_id={self.user_id}"
            f"&market=&page=1&page_size={page_size}"
        )
        data = self._get(url)
        if data is None:
            return []

        orders = []
        for item in data.get('data', []):
            vol = float(item.get('trading_volumn', 0))
            orders.append({
                'market':     item.get('market'),
                'side':       item.get('side'),
                'volume':     vol,
                'price':      float(item.get('average_price', 0)),
                'last_price': float(item.get('last_price', 0)),
                'time':       item.get('create_time'),
                'leverage':   item.get('leverage', 0),
            })
        return orders

    def get_latest_order_time(self):
        orders = self.fetch_latest_orders(page_size=1)
        return orders[0]['time'] if orders else 0

    def fetch_top_contracts(self, top_n=3):
        if self.active_markets:
            top = self.active_markets[:top_n]
            print(f"   Auto-detected top contracts: {top}")
            return top
        return ['BTC_USDT', 'ETH_USDT']

    # ------------------------------------------------------------------ #
    #  Parsers
    # ------------------------------------------------------------------ #

    def _parse_detail(self, data):
        raw = data.get('data', data)
        config = raw.get('config', {})
        profit = raw.get('profit', {})
        uinfo = config.get('user_info', {})
        markets = [m['market'] for m in config.get('markets', [])]
        return {
            'name':            uinfo.get('nick_en', 'Unknown'),
            'last_trade_time': profit.get('last_trade_time', 0),
            'aum':             float(profit.get('aum', 0)),
            'status':          profit.get('status', 'unknown'),
            'win_rate_month':  float(profit.get('month_win_rate', 0)),
            'total_profit':    float(profit.get('profit', 0)),
            'markets':         markets,
        }

    def _parse_positions(self, data):
        if data is None:
            return {}
        items = data if isinstance(data, list) else data.get('data', [])
        positions = {}
        for item in items:
            contract = item.get('contract') or item.get('market')
            size = float(item.get('size', 0))
            price = float(item.get('entry_price', 0)
                          or item.get('avg_price', 0))
            if contract and size != 0:
                positions[contract] = {
                    'contract': contract,
                    'size':     size,
                    'price':    price,
                    'side':     'LONG' if size > 0 else 'SHORT',
                }
        return positions

    # ------------------------------------------------------------------ #
    #  Core logic
    # ------------------------------------------------------------------ #

    def initialize(self):
        """First fetch — logs in, sets baseline, prints trader summary"""
        print(f"🔍 Fetching trader profile (ID: {self.user_id})...")

        raw = self.fetch_detail()
        if raw is None:
            return False

        parsed = self._parse_detail(raw)

        self.trader_name = parsed['name']
        self.last_trade_time = parsed['last_trade_time']
        self.last_aum = parsed['aum']
        self.trader_capital = parsed['aum']
        self.active_markets = parsed['markets']
        self.initialized = True

        print(f"✅ Trader:          {self.trader_name}")
        print(f"   Capital (AUM):   ${parsed['aum']:>12,.2f}")
        print(f"   Status:          {parsed['status']}")
        print(f"   Win rate/month:  {parsed['win_rate_month']*100:.1f}%")
        print(f"   Total profit:    ${parsed['total_profit']:>12,.2f}")
        print(
            f"   Last trade:      {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(parsed['last_trade_time']))}")
        print(f"   Active markets:  {len(self.active_markets)} contracts")
        print(f"   Top markets:     {', '.join(self.active_markets[:4])}")

        pos_data = self.fetch_positions()
        positions = self._parse_positions(pos_data)
        if positions:
            print(f"\n   📊 Open positions ({len(positions)}):")
            for c, p in positions.items():
                print(
                    f"      {c}: {p['side']} | size {p['size']} | entry ${p['price']}")
        else:
            print(f"\n   📊 No open positions right now")

        self.last_order_time = self.get_latest_order_time()
        if self.last_order_time:
            print(
                f"   Last order:      {time.strftime('%H:%M:%S', time.localtime(self.last_order_time))}")

        return True

    def poll_once(self):
        """
        Single poll cycle — two detection layers.
        Returns signal dict if new trade detected, else None.
        """
        if not self.initialized:
            return None

        raw = self.fetch_detail()
        if raw is None:
            return None

        parsed = self._parse_detail(raw)
        new_trade_time = parsed['last_trade_time']

        latest_orders = self.fetch_latest_orders(page_size=3)
        new_order_time = latest_orders[0]['time'] if latest_orders else 0

        if (new_trade_time == self.last_trade_time and
                new_order_time == self.last_order_time):
            return None

        aum_change = parsed['aum'] - self.last_aum
        pos_data = self.fetch_positions()
        positions = self._parse_positions(pos_data)

        new_orders = [
            o for o in latest_orders
            if o['time'] > self.last_order_time
        ] if latest_orders else []

        signal = {
            'trigger':       'trade_detected',
            'trader':        self.trader_name,
            'trader_id':     self.user_id,
            'detected_at':   time.time(),
            'trade_time':    new_trade_time or new_order_time,
            'aum_before':    self.last_aum,
            'aum_after':     parsed['aum'],
            'aum_change':    aum_change,
            'positions':     positions,
            'new_orders':    new_orders,
            'latest_trade':  latest_orders[0] if latest_orders else None,
            'watch_markets': self.active_markets[:6],
        }

        self.last_trade_time = new_trade_time
        self.last_order_time = new_order_time
        self.last_aum = parsed['aum']

        return signal

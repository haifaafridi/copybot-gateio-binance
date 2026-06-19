import os
import time
from dotenv import load_dotenv, set_key

load_dotenv("config/.env")


class GateIOAuth:
    """
    Gate.io authentication — semi-automated.
    Opens visible browser, fills credentials, user solves CAPTCHA once,
    bot saves cookies and runs automatically for 23 hours.
    """

    COOKIE_LIFETIME = 23 * 3600

    def __init__(self):
        self.email = os.getenv("GATEIO_EMAIL", "")
        self.password = os.getenv("GATEIO_PASSWORD", "")

        if not self.email or not self.password:
            raise ValueError(
                "\n❌ Gate.io credentials missing in config/.env\n"
                "   Add:\n"
                "     GATEIO_EMAIL=your@email.com\n"
                "     GATEIO_PASSWORD=yourpassword\n"
            )

        # Read expiry from .env so it survives across instances
        saved_expiry = os.getenv("GATEIO_COOKIE_EXPIRY", "0")
        self.cookie_expiry = float(saved_expiry)

    def is_expired(self):
        """
        Checks if cookies are expired.
        Also checks that cookies actually exist in .env.
        """
        cookie = os.getenv("GATEIO_COOKIE", "")
        if not cookie or len(cookie) < 20:
            return True   # no cookies saved yet
        return time.time() > self.cookie_expiry

    def get_headers(self):
        if self.is_expired():
            self.refresh()
        return {
            "accept":             "application/json, text/plain, */*",
            "accept-language":    "en-US,en;q=0.9",
            "cookie":             os.getenv("GATEIO_COOKIE", ""),
            "csrftoken":          os.getenv("GATEIO_CSRF", ""),
            "referer":            "https://www.gate.com/copytrading/leaderboard",
            "sec-ch-ua":          '"Chromium";v="148", "Google Chrome";v="148"',
            "sec-ch-ua-mobile":   "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest":     "empty",
            "sec-fetch-mode":     "cors",
            "sec-fetch-site":     "same-origin",
            "sub_website_id":     "0",
            "user-agent":         "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
        }

    def refresh(self):
        from playwright.sync_api import sync_playwright
        from playwright_stealth import Stealth  # Changed: Import the Stealth class

        print("\n" + "="*55)
        print("  GATE.IO SESSION REFRESH REQUIRED")
        print("="*55)
        print("  Browser opening — credentials auto-filled.")
        print("  Your only job: SOLVE THE CAPTCHA → click Log In")
        print("  Bot continues automatically after that.")
        print("="*55 + "\n")

        # Changed: Wrap sync_playwright() inside Stealth().use_sync()
        with Stealth().use_sync(sync_playwright()) as p:
            browser = p.chromium.launch(
                headless=False,
                args=['--disable-blink-features=AutomationControlled']
            )
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
                viewport={'width': 1280, 'height': 720},
            )
            page = context.new_page()

            # Changed: Removed the old stealth_sync(page) call from here

            try:
                page.goto("https://www.gate.com/login", timeout=30000)
                page.wait_for_load_state("networkidle", timeout=15000)

                page.click('text=Email/Username')
                page.wait_for_timeout(1000)

                page.wait_for_selector('input[type="text"]', timeout=8000)
                page.fill('input[type="text"]', self.email)
                page.wait_for_timeout(400)
                page.fill('input[type="password"]', self.password)
                page.wait_for_timeout(400)

                print("✅ Credentials filled")
                print("👉 Solve the CAPTCHA and click Log In")
                print("   Waiting up to 2 minutes...\n")

                page.wait_for_url(
                    lambda url: 'login' not in url and 'gate.com' in url,
                    timeout=120000
                )
                page.wait_for_load_state("networkidle", timeout=10000)
                page.wait_for_timeout(2000)

                print("✅ Login detected — saving cookies...")

                cookies = context.cookies()
                cookie_str = "; ".join(
                    f"{c['name']}={c['value']}"
                    for c in cookies
                    if 'gate.com' in c.get('domain', '')
                )
                csrf = next(
                    (c['value'] for c in cookies if c['name'] == 'csrftoken'),
                    ""
                )

                if not cookie_str:
                    raise RuntimeError("No cookies found after login")

                set_key("config/.env", "GATEIO_COOKIE", cookie_str)
                set_key("config/.env", "GATEIO_CSRF",   csrf)
                set_key("config/.env", "GATEIO_COOKIE", cookie_str)
                set_key("config/.env", "GATEIO_CSRF",   csrf)

                # Save expiry timestamp so new instances don't re-login
                expiry = time.time() + self.COOKIE_LIFETIME
                set_key("config/.env", "GATEIO_COOKIE_EXPIRY", str(expiry))

                load_dotenv("config/.env", override=True)
                self.cookie_expiry = expiry
                load_dotenv("config/.env", override=True)

                self.cookie_expiry = time.time() + self.COOKIE_LIFETIME
                print("✅ Session saved — valid for 23 hours\n")

            except Exception as e:
                browser.close()
                raise RuntimeError(f"Gate.io login failed: {e}")

            browser.close()

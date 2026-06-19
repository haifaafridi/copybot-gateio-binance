from dotenv import load_dotenv
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

load_dotenv("config/.env")


def test_login():
    from playwright.sync_api import sync_playwright
    import os

    email = os.getenv("GATEIO_EMAIL")
    password = os.getenv("GATEIO_PASSWORD")

    print(f"Email loaded:    {'✅' if email else '❌ MISSING'}")
    print(f"Password loaded: {'✅' if password else '❌ MISSING'}")

    if not email or not password:
        print("\n❌ Add GATEIO_EMAIL and GATEIO_PASSWORD to config/.env first")
        return

    print("\n🔐 Opening browser (visible so you can see what happens)...")

    with sync_playwright() as p:
        # headless=False so you can watch it
        browser = p.chromium.launch(headless=False, slow_mo=500)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = context.new_page()

        print("   Going to Gate.io login page...")
        page.goto("https://www.gate.com/login", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=15000)

        print(f"   Current URL: {page.url}")
        print(f"   Page title:  {page.title()}")

        # Take screenshot so we can see the page
        page.screenshot(path="tests/login_page.png")
        print("   Screenshot saved to tests/login_page.png")

        # Try to find email field
        print("\n   Looking for email input...")
        # Click Email/Username tab first
        print("   Clicking Email/Username tab...")
        page.click('text=Email/Username')
        page.wait_for_timeout(1500)

        # Now look for email field
        print("   Looking for email input...")
        selectors_to_try = [
            'input[type="text"]',
            'input[name="username"]',
            'input[placeholder*="email" i]',
            'input[placeholder*="Email" i]',
        ]

        found_email = False
        for sel in selectors_to_try:
            try:
                el = page.query_selector(sel)
                if el:
                    print(f"   ✅ Found email field: {sel}")
                    found_email = True
                    page.fill(sel, email)
                    break
            except:
                pass

        found_email = False
        for sel in selectors_to_try:
            try:
                el = page.query_selector(sel)
                if el:
                    print(f"   ✅ Found email field: {sel}")
                    found_email = True
                    page.fill(sel, email)
                    break
            except:
                pass

        if not found_email:
            print("   ❌ Could not find email input field")
            print("   Waiting 10s for you to inspect the browser...")
            page.wait_for_timeout(10000)
            browser.close()
            return

        # Try password field
        print("   Looking for password input...")
        try:
            page.fill('input[type="password"]', password)
            print("   ✅ Password filled")
        except:
            print("   ❌ Could not find password field")

        # Screenshot after filling
        page.screenshot(path="tests/login_filled.png")
        print("   Screenshot saved to tests/login_filled.png")

        # Try submit
        print("   Looking for submit button...")
        submit_selectors = [
            'button[type="submit"]',
            'button:has-text("Log In")',
            'button:has-text("Sign In")',
            'button:has-text("Login")',
            '.login-btn',
        ]

        for sel in submit_selectors:
            try:
                el = page.query_selector(sel)
                if el:
                    print(f"   ✅ Found submit button: {sel}")
                    page.click(sel)
                    break
            except:
                pass

        print("\n   Waiting 8 seconds to see what happens after submit...")
        page.wait_for_timeout(8000)

        print(f"   URL after submit: {page.url}")
        page.screenshot(path="tests/login_after.png")
        print("   Screenshot saved to tests/login_after.png")

        # Check if login succeeded
        if 'login' not in page.url:
            print("\n✅ LOGIN SUCCESSFUL")

            cookies = context.cookies()
            cookie_names = [c['name'] for c in cookies]
            print(f"   Cookies received: {len(cookies)}")
            print(f"   Has 'token': {'token' in cookie_names}")
            print(f"   Has 'csrftoken': {'csrftoken' in cookie_names}")
            print(f"   Has 'is_login': {'is_login' in cookie_names}")
        else:
            print("\n⚠️  Still on login page — check screenshots for what went wrong")
            print("   Possible causes:")
            print("   - CAPTCHA appeared")
            print("   - 2FA required")
            print("   - Wrong credentials")
            print("   - Different page structure")

        input("\n   Press Enter to close browser...")
        browser.close()


test_login()

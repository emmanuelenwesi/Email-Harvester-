#!/usr/bin/env python3

import re
import os
import sys
import time
import queue
import random
import shutil
import signal
import subprocess
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor

try:
    import requests
    import tldextract
    from bs4 import BeautifulSoup
    from colorama import Fore, Style, init
except ImportError:
    print("\n[!] Missing libraries. Install with:")
    print("pip install requests beautifulsoup4 lxml tldextract colorama")
    sys.exit(1)

init(autoreset=True)

# =========================
# CONFIG
# =========================
TARGET = ""
MAX_DEPTH = 2
THREADS = 5
TIMEOUT = 10
OUTPUT_FILE = "emails.txt"

VERBOSE = True
EMAIL_ONLY = False
RUNNING = True

# =========================
# GLOBALS
# =========================
visited = set()
found_emails = set()
q = queue.Queue()

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Mozilla/5.0 (X11; Linux x86_64)",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)",
]

EMAIL_REGEX = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"

# =========================
# ASCII ART
# =========================
ASCII_ART = rf"""{Fore.RED}

███████╗███████╗██╗ █████╗ ███████╗
██╔════╝██╔════╝██║██╔══██╗██╔════╝
█████╗  ███████╗██║███████║███████╗
██╔══╝  ╚════██║██║██╔══██║╚════██║
███████╗███████║██║██║  ██║███████║
╚══════╝╚══════╝╚═╝╚═╝  ╚═╝╚══════╝

{Fore.CYAN}ESIAS TOOL - Email Harvester
"""

# =========================
# CLEAR SCREEN
# =========================
def clear():
    os.system("cls" if os.name == "nt" else "clear")

# =========================
# CTRL + C HANDLER
# =========================
def signal_handler(sig, frame):
    global RUNNING
    print(f"\n{Fore.RED}[!] Stopping scan safely...")

    RUNNING = False

    save_results()

    try:
        while not q.empty():
            q.get_nowait()
            q.task_done()
    except:
        pass

    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

# =========================
# VALIDATE URL
# =========================
def validate_url(url):
    try:
        parsed = urlparse(url)
        return parsed.scheme in ["http", "https"] and parsed.netloc
    except:
        return False

# =========================
# DOMAIN CHECK
# =========================
def same_domain(base, target):
    try:
        return (
            tldextract.extract(base).registered_domain ==
            tldextract.extract(target).registered_domain
        )
    except:
        return False

# =========================
# FETCH REQUESTS
# =========================
def fetch_requests(url):
    try:
        headers = {"User-Agent": random.choice(USER_AGENTS)}

        r = requests.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=True)

        if r.status_code != 200:
            return None

        if "text/html" not in r.headers.get("Content-Type", ""):
            return None

        return r.text

    except:
        if VERBOSE:
            print(Fore.RED + f"[REQUEST ERROR] {url}")
        return None

# =========================
# FETCH CURL
# =========================
def fetch_curl(url):
    try:
        if not shutil.which("curl"):
            return None

        cmd = [
            "curl", "-L", "-s",
            "--max-time", str(TIMEOUT),
            "-A", random.choice(USER_AGENTS),
            url
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.stdout

    except:
        return None

# =========================
# FETCH PAGE
# =========================
def fetch_page(url):
    html = fetch_requests(url)
    if html:
        return html
    return fetch_curl(url)

# =========================
# EXTRACT EMAILS
# =========================
def extract_emails(html):
    try:
        return set(
            e.lower().strip()
            for e in re.findall(EMAIL_REGEX, html)
        )
    except:
        return set()

# =========================
# EXTRACT LINKS
# =========================
def extract_links(base, html):
    links = set()
    try:
        soup = BeautifulSoup(html, "lxml")
        for a in soup.find_all("a", href=True):
            full = urljoin(base, a["href"])
            if full.startswith("http"):
                links.add(full)
    except:
        pass
    return links

# =========================
# PROCESS URL
# =========================
def process_url(url, depth):
    global visited, found_emails

    if not RUNNING:
        return

    if url in visited or depth > MAX_DEPTH:
        return

    visited.add(url)

    if VERBOSE and not EMAIL_ONLY:
        print(Fore.CYAN + f"[+] Crawling: {url}")

    html = fetch_page(url)
    if not html:
        return

    emails = extract_emails(html)

    for email in emails:
        if email not in found_emails:
            found_emails.add(email)

            if EMAIL_ONLY:
                print(email)
            else:
                print(Fore.GREEN + f"[EMAIL] {email}")

    for link in extract_links(url, html):
        if same_domain(TARGET, link):
            q.put((link, depth + 1))

# =========================
# WORKER
# =========================
def worker():
    global RUNNING

    while RUNNING:
        try:
            url, depth = q.get(timeout=2)
        except queue.Empty:
            return

        try:
            process_url(url, depth)
        except Exception as e:
            if VERBOSE:
                print(Fore.RED + f"[WORKER ERROR] {e}")
        finally:
            try:
                q.task_done()
            except:
                pass

# =========================
# SAVE
# =========================
def save_results():
    try:
        with open(OUTPUT_FILE, "w") as f:
            for e in sorted(found_emails):
                f.write(e + "\n")

        print(Fore.YELLOW + f"\n[+] Saved {len(found_emails)} emails")

    except Exception as e:
        print(Fore.RED + f"[SAVE ERROR] {e}")

# =========================
# START SCAN
# =========================
def start_scan():
    global visited, found_emails, q, RUNNING

    RUNNING = True
    visited.clear()
    found_emails.clear()
    q = queue.Queue()

    if not validate_url(TARGET):
        print("[!] Invalid URL")
        input()
        return

    clear()
    print(ASCII_ART)

    print(Fore.YELLOW + f"[TARGET] {TARGET}")
    print(Fore.YELLOW + f"[DEPTH ] {MAX_DEPTH}")
    print(Fore.YELLOW + f"[THREADS] {THREADS}")
    print(Fore.YELLOW + f"[VERBOSE] {VERBOSE}")
    print(Fore.YELLOW + f"[EMAIL ONLY] {EMAIL_ONLY}\n")

    q.put((TARGET, 0))

    try:
        with ThreadPoolExecutor(max_workers=THREADS) as ex:
            for _ in range(THREADS):
                ex.submit(worker)

        q.join()
        save_results()

    except Exception as e:
        print(Fore.RED + f"[SCAN ERROR] {e}")

    input("\nPress ENTER...")

# =========================
# HELP
# =========================
def help_menu():
    clear()
    print(ASCII_ART)
    print("HELP\n")
    print("CTRL + C = stop scan safely")
    print("Verbose = shows crawling logs")
    print("Email-only = prints only emails")
    input("\nENTER...")

# =========================
# SETTINGS
# =========================
def settings_menu():
    global TARGET, MAX_DEPTH, THREADS, VERBOSE, EMAIL_ONLY

    while True:
        clear()
        print(ASCII_ART)

        print("SETTINGS\n")
        print(f"1 Target     : {TARGET}")
        print(f"2 Depth      : {MAX_DEPTH}")
        print(f"3 Threads    : {THREADS}")
        print(f"4 Verbose    : {VERBOSE}")
        print(f"5 EmailOnly  : {EMAIL_ONLY}")
        print("6 Back\n")

        c = input("> ")

        try:
            if c == "1":
                TARGET = input("URL: ")

            elif c == "2":
                MAX_DEPTH = int(input("Depth: "))

            elif c == "3":
                THREADS = int(input("Threads: "))

            elif c == "4":
                VERBOSE = not VERBOSE

            elif c == "5":
                EMAIL_ONLY = not EMAIL_ONLY

            elif c == "6":
                return

        except:
            print("error")
            time.sleep(1)

# =========================
# MENU
# =========================
def main_menu():
    while True:
        clear()
        print(ASCII_ART)

        print("1 Start Scan")
        print("2 Settings")
        print("3 Help")
        print("4 Exit\n")

        c = input("> ")

        if c == "1":
            start_scan()
        elif c == "2":
            settings_menu()
        elif c == "3":
            help_menu()
        elif c == "4":
            sys.exit(0)

# =========================
# RUN
# =========================
if __name__ == "__main__":
    main_menu()
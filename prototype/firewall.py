#!/usr/bin/env python3
import sys
import json
import time
import socket
import logging
import threading
import queue
import signal
from pathlib import Path
from datetime import datetime

# External dependency: pip install dnslib
from dnslib import DNSRecord, RCODE, QTYPE
from dnslib.server import DNSServer, BaseResolver

# --- Configuration ---
UPSTREAM_DNS = ("130.238.4.133", 53) # UU DNS
LISTEN_ADDR = "127.0.0.1"
LISTEN_PORT = 5353
WHITELIST_FILE = Path("whitelist.json")
TEMP_TTL_SECONDS = 300  # 5 Minutes

# Colors for Terminal
CYAN = "\033[96m"
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"

# Disable default logging to keep the CLI clean
log = logging.getLogger("dns_firewall")
log.setLevel(logging.INFO)

class WhitelistManager:
    """Manages permanent and temporary whitelists."""
    def __init__(self):
        self.permanent = set()
        self.temporary = {} # {domain: expiration_timestamp}
        self.lock = threading.Lock()
        self.load()

    def load(self):
        with self.lock:
            if WHITELIST_FILE.exists():
                try:
                    with open(WHITELIST_FILE, 'r') as f:
                        data = json.load(f)
                        self.permanent = set(data.get("permanent", []))
                except Exception as e:
                    print(f"{RED}Error loading whitelist: {e}{RESET}")

    def save(self):
        with self.lock:
            try:
                data = {"permanent": list(self.permanent)}
                with open(WHITELIST_FILE, 'w') as f:
                    json.dump(data, f, indent=2)
            except Exception as e:
                print(f"{RED}Error saving whitelist: {e}{RESET}")

    def is_allowed(self, domain: str) -> bool:
        domain = domain.rstrip('.')
        with self.lock:
            if domain in self.permanent:
                return True
            if domain in self.temporary:
                if time.time() < self.temporary[domain]:
                    return True
                else:
                    del self.temporary[domain]
            return False

    def add_permanent(self, domain: str):
        domain = domain.rstrip('.')
        with self.lock:
            self.permanent.add(domain)
        self.save()
        print(f"{GREEN}[✓] Permanently whitelisted: {domain}{RESET}")

    def add_temporary(self, domain: str, duration=TEMP_TTL_SECONDS):
        domain = domain.rstrip('.')
        with self.lock:
            self.temporary[domain] = time.time() + duration
        print(f"{YELLOW}[~] Temporarily allowed: {domain} ({duration}s){RESET}")

class PendingRequest:
    """Container for passing requests between threads."""
    def __init__(self, domain):
        self.domain = domain
        self.event = threading.Event()
        self.action = "BLOCK"

class CLIHandler:
    """Handles interaction via the Standard Input/Output."""
    def __init__(self):
        self.request_queue = queue.Queue()

    def ask_user(self, domain: str) -> str:
        # Create a request object
        req = PendingRequest(domain)
        # Put it in the queue for the Main Thread to process
        self.request_queue.put(req)
        # Wait for the Main Thread to process it
        # DNS clients usually timeout after 2-5s, so we must be quick
        processed = req.event.wait(timeout=10.0)
        
        if not processed:
            return "BLOCK"
        return req.action

    def process_queue_loop(self):
        """Main loop that prints prompts and reads input."""
        print(f"{CYAN}DNS Firewall Running. Waiting for requests...{RESET}")
        print("Legend: [p]ermanent, [t]emporary, [o]nce, [b]lock")
        
        while True:
            try:
                # Block until a request arrives
                req = self.request_queue.get()
                
                # Clear line/formatting if needed, but simple print is safer
                timestamp = datetime.now().strftime("%H:%M:%S")
                print(f"\n{YELLOW}[?] {timestamp} Request for: {RESET}{CYAN}{req.domain}{RESET}")
                
                valid = False
                while not valid:
                    try:
                        # This blocks waiting for user keyboard input
                        choice = input(f"    Action (p/t/o/b) [b]: ").strip().lower()
                    except EOFError:
                        sys.exit(0)

                    if choice == 'p':
                        req.action = "PERM"
                        valid = True
                    elif choice == 't':
                        req.action = "TEMP"
                        valid = True
                    elif choice == 'o':
                        req.action = "ALLOW_ONCE"
                        valid = True
                    elif choice == 'b' or choice == '':
                        req.action = "BLOCK"
                        valid = True
                
                # Signal the waiting DNS thread
                req.event.set()
                self.request_queue.task_done()
                
            except KeyboardInterrupt:
                print("\nExiting...")
                sys.exit(0)

class InteractiveResolver(BaseResolver):
    def __init__(self, whitelist_mgr, cli_handler):
        self.whitelist = whitelist_mgr
        self.cli = cli_handler

    def resolve(self, request, handler):
        qname = str(request.q.qname)
        reply = request.reply()
        
        # 1. Check Whitelist
        if self.whitelist.is_allowed(qname):
            return self.forward_query(request)

        # 2. Ask User via CLI Queue
        # Note: This pauses the DNS thread associated with this specific request
        action = self.cli.ask_user(qname)

        # 3. Handle Decision
        if action == "PERM":
            self.whitelist.add_permanent(qname)
            return self.forward_query(request)
        elif action == "TEMP":
            self.whitelist.add_temporary(qname)
            return self.forward_query(request)
        elif action == "ALLOW_ONCE":
            return self.forward_query(request)
        else:
            # Block / NXDOMAIN
            print(f"{RED}[X] Blocked: {qname}{RESET}")
            reply.header.rcode = RCODE.NXDOMAIN
            return reply

    def forward_query(self, request):
        try:
            proxy_r = request.send(UPSTREAM_DNS[0], UPSTREAM_DNS[1], timeout=2)
            return DNSRecord.parse(proxy_r)
        except Exception as e:
            print(f"{RED}Upstream Error for {request.q.qname}: {e}{RESET}")
            reply = request.reply()
            reply.header.rcode = RCODE.SERVFAIL
            return reply

def main():
    # Setup components
    whitelist_mgr = WhitelistManager()
    cli_handler = CLIHandler()
    resolver = InteractiveResolver(whitelist_mgr, cli_handler)

    # Start DNS Server in a background thread
    server = DNSServer(resolver, port=LISTEN_PORT, address=LISTEN_ADDR)
    server_thread = threading.Thread(target=server.server.serve_forever)
    server_thread.daemon = True
    server_thread.start()

    # Handle Ctrl+C gracefully
    def handle_sigint(sig, frame):
        print("\nShutting down DNS Firewall...")
        sys.exit(0)
    signal.signal(signal.SIGINT, handle_sigint)

    # Run the UI Loop in the Main Thread
    # This is required because 'input()' must run in the main thread
    try:
        cli_handler.process_queue_loop()
    except PermissionError:
        print(f"{RED}Error: Cannot bind port 53. Permission denied.{RESET}")
        print("Run: sudo setcap 'cap_net_bind_service=+ep' /path/to/python")

if __name__ == '__main__':
    main()
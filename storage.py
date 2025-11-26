import json
import time
import threading
import hashlib
from config import WHITELIST_FILE, TEMP_TTL_SECONDS, MODE_DEFAULT

class StorageManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.permanent = set()
        self.blocked = set()   # <--- New Blacklist
        self.temporary = {}
        self.allow_once = set()
        self.pending = set()
        
        self.redirections = {} 

        self.mode = MODE_DEFAULT
        self.records = set()
        
        self.load_data()

    def load_data(self):
        with self.lock:
            if WHITELIST_FILE.exists():
                try:
                    with open(WHITELIST_FILE, 'r') as f:
                        data = json.load(f)
                        self.permanent = set(data.get("permanent", []))
                        self.blocked = set(data.get("blocked", []))
                        self.redirections = data.get("redirections", {}) # <--- Load
                except Exception as e:
                    print(f"Error loading rules: {e}")

    def save_data(self):
        with self.lock:
            try:
                data = {
                    "permanent": list(self.permanent),
                    "blocked": list(self.blocked),
                    "redirections": self.redirections # <--- Save
                }
                with open(WHITELIST_FILE, 'w') as f:
                    json.dump(data, f, indent=2)
            except Exception as e:
                print(f"Error saving rules: {e}")

    def set_mode(self, mode_code):
        with self.lock:
            self.mode = mode_code

    def add_record(self, domain):
        domain = domain.rstrip('.')
        with self.lock:
            self.records.add(domain)

    def clear_records(self):
        with self.lock:
            self.records.clear()

    def add_redirection(self, source, target):
        source = source.rstrip('.')
        with self.lock:
            self.redirections[source] = target
            # Remove from pending/blocks to avoid conflicts
            self.pending.discard(source)
            self.blocked.discard(source)
        self.save_data()

    def remove_redirection(self, source):
        source = source.rstrip('.')
        with self.lock:
            if source in self.redirections:
                del self.redirections[source]
        self.save_data()

    # --- Query Checks ---
    def check_status(self, domain: str) -> str:
        """Returns: 'ALLOW', 'BLOCK', or 'UNKNOWN'"""
        domain = domain.rstrip('.')
        with self.lock:
            if domain in self.blocked:
                return 'BLOCK'
            
            if domain in self.permanent:
                return 'ALLOW'
            
            if domain in self.temporary:
                if time.time() < self.temporary[domain]:
                    return 'ALLOW'
                else:
                    del self.temporary[domain]
            
            if domain in self.allow_once:
                self.allow_once.remove(domain)
                return 'ALLOW'
            
            return 'UNKNOWN'

    # --- Pending Management ---
    def add_pending(self, domain: str):
        domain = domain.rstrip('.')
        with self.lock:
            # Don't queue if it's already decided (Perm, Temp, or Blocked)
            if (domain not in self.permanent and 
                domain not in self.temporary and 
                domain not in self.blocked):
                self.pending.add(domain)

    def get_pending_count(self):
        with self.lock: return len(self.pending)
        
    def clear_pending(self):
        with self.lock: self.pending.clear()

    # --- Commits ---
    def commit_action(self, domain: str, action: str):
        domain = domain.rstrip('.')
        with self.lock:
            self.pending.discard(domain)

            if action == "PERM":
                self.permanent.add(domain)
                self.blocked.discard(domain)     # Remove from block if there
                if domain in self.temporary: del self.temporary[domain]
            
            elif action == "BLOCK":
                self.blocked.add(domain)         # Add to block
                self.permanent.discard(domain)   # Remove from perm if there
                if domain in self.temporary: del self.temporary[domain]

            elif action == "TEMP":
                self.temporary[domain] = time.time() + TEMP_TTL_SECONDS
                # Temp overrides block/perm temporarily? Usually just add to temp.
            
            elif action == "ONCE":
                self.allow_once.add(domain)

            elif action == "REMOVE":
                self.permanent.discard(domain)
                self.blocked.discard(domain)
                if domain in self.temporary: del self.temporary[domain]
        
        if action in ["PERM", "BLOCK", "REMOVE"]:
            self.save_data()
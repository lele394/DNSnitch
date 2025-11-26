#!/usr/bin/env python3
import threading
import logging
import config
from storage import StorageManager
from dns_engine import start_dns_server
from ui import ConsoleUI
from log_handler import LOG_BUFFER # <--- Import

def setup_logging():
    # 1. Clear existing
    root_log = logging.getLogger()
    root_log.handlers = []

    # 2. File Handler (Persist to disk)
    file_fmt = logging.Formatter('%(asctime)s - %(message)s', datefmt='%H:%M:%S')
    file_handler = logging.FileHandler(config.LOG_FILE)
    file_handler.setFormatter(file_fmt)

    # 3. Memory Handler (For UI)
    mem_fmt = logging.Formatter('%(asctime)s - %(message)s', datefmt='%H:%M:%S')
    LOG_BUFFER.setFormatter(mem_fmt)

    # 4. Configure DNSLib Logger
    dns_log = logging.getLogger("dnslib")
    dns_log.setLevel(logging.INFO)
    dns_log.propagate = False
    
    # Attach both handlers
    dns_log.addHandler(file_handler)
    dns_log.addHandler(LOG_BUFFER) # <--- Add memory handler

def main():
    setup_logging()
    storage = StorageManager()
    server = start_dns_server(storage)
    
    dns_thread = threading.Thread(target=server.server.serve_forever)
    dns_thread.daemon = True
    dns_thread.start()

    try:
        # Pass the log buffer to UI
        ui = ConsoleUI(storage, LOG_BUFFER) 
        ui.run()
    except KeyboardInterrupt:
        # This catches the 'raise KeyboardInterrupt' from the Exit command
        # and Ctrl+C presses. We just exit cleanly.
        pass
    except Exception as e:
        # Stop Curses first to see error if it wasn't handled by wrapper
        try: 
            import curses
            curses.endwin()
        except: 
            pass
        print(f"Fatal Error: {e}")

if __name__ == '__main__':
    main()
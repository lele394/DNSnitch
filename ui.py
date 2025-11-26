import curses
import time
import config
import shlex
from curses import wrapper
from commands import register_all_commands, CommandContext

class ConsoleUI:
    def __init__(self, storage, log_handler):
        self.ctx = CommandContext(storage)
        self.log_handler = log_handler
        
        self.registry = {}
        register_all_commands(self.registry)
        
        self.input_buffer = ""
        
        # Scroll States
        self.console_offset = 0
        self.queue_offset = 0
        self.logs_offset = 0
        self.records_offset = 0
        
        # Monitor State
        self.monitor_col_idx = 0 
        self.monitor_offsets = [0, 0, 0] 

        self.colors = {} 

    def init_colors(self):
        curses.start_color()
        curses.use_default_colors()

        # 1. Apply definitions from Config
        for pair_id, (fg, bg) in config.Theme.COLOR_DEFINITIONS.items():
            curses.init_pair(pair_id, fg, bg)

        # 2. Map Logical Names to Curses Pairs for easy access in code
        self.colors = {
            'DEFAULT':  curses.color_pair(config.Theme.PAIR_DEFAULT),
            'OK':       curses.color_pair(config.Theme.PAIR_OK),
            'WARN':     curses.color_pair(config.Theme.PAIR_WARN),
            'ERR':      curses.color_pair(config.Theme.PAIR_ERR),
            'CYAN':     curses.color_pair(config.Theme.PAIR_CYAN),
            'MUTED':    curses.color_pair(config.Theme.PAIR_MUTED),
            'NEON':     curses.color_pair(config.Theme.PAIR_NEON),
            'SELECTED': curses.color_pair(config.Theme.PAIR_SELECTED_ROW),
        }
        
        # 3. State Color Mapping
        self.state_colors = {
            'PERM': 'OK', 'TEMP': 'WARN', 'ONCE': 'CYAN', 
            'BLOCK': 'ERR', 'NONE': 'MUTED', 'REMOVE': 'ERR'
        }

        # Print Banner & Help on startup
        self.ctx.print(config.BANNER, 'NEON')
        self.ctx.print(" Version 1.0.0 | System Secure", 'MUTED')
        self.ctx.print("", 'DEFAULT')
        if 'help' in self.registry:
            self.registry['help'].execute(self.ctx, [])

    def process_command(self, cmd_line):
        parts = shlex.split(cmd_line)
        if not parts: return
        trigger = parts[0].lower()
        args = parts[1:]

        # --- UPDATED ACTION SHORTCUTS ---
        # Added 'rm' and 'del' to the list
        quick_actions = ['p', 't', 'o', 'b', 'rm', 'del']
        
        if trigger in quick_actions and hasattr(self.ctx, 'selection'):
            if not self.ctx.selection:
                self.ctx.print("No domains selected. Use 's <id/domain>' first.", 'WARN')
                return

            # Map triggers to Storage Actions
            mapping = {
                'p': 'PERM', 
                't': 'TEMP', 
                'o': 'ONCE', 
                'b': 'BLOCK',
                'rm': 'REMOVE',
                'del': 'REMOVE'
            }
            state = mapping[trigger]
            
            for d in self.ctx.selection:
                self.ctx.workspace[d] = state
            
            # Use 'ERR' color for Remove/Block, 'OK' for others
            msg_color = 'ERR' if state in ['BLOCK', 'REMOVE'] else 'OK'
            self.ctx.print(f"Staged {len(self.ctx.selection)} items as {state}.", msg_color)
            return

        if trigger in self.registry:
            self.registry[trigger].execute(self.ctx, args)
        else:
            self.ctx.print(f"Unknown command: {trigger}", 'ERR')

    # --- DRAWING ---

    def draw_header(self, stdscr):
        h, w = stdscr.getmaxyx()
        pending = self.ctx.storage.get_pending_count()
        staged = len(self.ctx.workspace)
        
        # 1. Title + Mode Indicator
        title = " DNSnitch "
        
        # Determine Mode text and color
        mode = self.ctx.storage.mode
        if mode == config.MODE_DEFAULT:
            mode_txt = " [DFT] "
            mode_color = curses.color_pair(config.Theme.PAIR_MODE_DFT)
        elif mode == config.MODE_RECORD:
            mode_txt = " [REC] "
            mode_color = curses.color_pair(config.Theme.PAIR_MODE_REC) | curses.A_BLINK
        else: # RBL
            mode_txt = " [RBL] "
            mode_color = curses.color_pair(config.Theme.PAIR_MODE_REC)
            
        # Draw Background
        stdscr.attron(curses.color_pair(config.Theme.PAIR_HEADER_BG))
        stdscr.move(0, 0)
        stdscr.addstr(" " * (w-1))
        
        # Draw Title
        stdscr.addstr(0, 1, title, curses.A_BOLD)
        stdscr.attroff(curses.color_pair(config.Theme.PAIR_HEADER_BG))
        
        # Draw Mode (Next to title)
        stdscr.addstr(0, 1 + len(title), mode_txt, mode_color)

        # 2. Draw Tabs
        tabs = ["[F1] CONSOLE", "[F2] MON", "[F3] QUEUE", "[F4] LOGS", "[F5] REDIR", "[F6] RECS"]
        # Calculate start X position for tabs (e.g., col 15)
        curr_x = 1 + len(title) + len(mode_txt) + 2
        
        for i, t in enumerate(tabs):
            # Shorten names if window small
            if w < 100: t = t.replace("CONSOLE", "CON").replace("MONITOR", "MON").replace("QUEUE", "Q").replace("REDIRECTS", "R").replace("RECORDS", "REC")

            if i == self.ctx.ui_tab:
                color = curses.color_pair(config.Theme.PAIR_TAB_ACTIVE)
            else:
                color = curses.color_pair(config.Theme.PAIR_TAB_INACTIVE)
            
            if curr_x + len(t) < w - 25: # Don't overwrite stats
                stdscr.addstr(0, curr_x, t, color)
                curr_x += len(t) + 1

        # 3. Stats
        stats = f" Pend: {pending} | Staged: {staged} "
        stdscr.addstr(0, w - len(stats) - 1, stats, curses.color_pair(config.Theme.PAIR_HEADER_BG))


    def draw_records(self, win):
            """F6: Records Tab"""
            h, w = win.getmaxyx()
            win.erase()

            with self.ctx.storage.lock:
                # Sort records alphabetically
                recs = sorted(list(self.ctx.storage.records))
                blocked_set = self.ctx.storage.blocked # Reference for checking status

            header = f" RECORDED DOMAINS: {len(recs)} | Clear: 'crec' "
            win.addstr(0, 0, header, curses.color_pair(config.Theme.PAIR_REC_HEADER))
            
            if not recs:
                win.addstr(2, 1, "No records captured yet.", self.colors['OK'])
                win.addstr(3, 1, "Switch mode with 'm rec' to start recording.", self.colors['MUTED'])
                win.refresh()
                return
                
            # Prepare list for generic drawer
            display_list = []
            for domain in recs:
                # Check if domain is blocked
                if domain in blocked_set:
                    # Red text
                    display_list.append((f"  {domain} [BLOCKED]", config.Theme.PAIR_REC_BLOCKED))
                else:
                    # Default text
                    display_list.append((f"  {domain}", 'DEFAULT'))

            self._draw_generic_list(win, display_list, self.records_offset, start_y=1)


    def draw_console(self, win):
        win.erase()
        self._draw_generic_list(win, self.ctx.console_buffer, self.console_offset)

    def draw_logs(self, win):
        win.erase()
        with self.log_handler.lock:
            raw_logs = list(self.log_handler.buffer)
        colored_logs = []
        for level, msg in raw_logs:
            c = 'DEFAULT'
            if 'ERROR' in level: c = 'ERR'
            elif 'WARN' in level: c = 'WARN'
            elif 'INFO' in level: c = 'OK'
            colored_logs.append((msg, c))
        self._draw_generic_list(win, colored_logs, self.logs_offset)

    def draw_queue(self, win):
        h, w = win.getmaxyx()
        win.erase()

        with self.ctx.storage.lock:
            pending_list = sorted(list(self.ctx.storage.pending))

        header = f" TOTAL: {len(pending_list)} "
        usage = " | 's <id/name>' | Actions: p, b, rm | Apply: 'a' "
        
        win.attron(curses.color_pair(config.Theme.PAIR_HEADER_BG))
        win.move(0, 0); win.addstr(" " * (w-1))
        win.addstr(0, 0, header, curses.A_BOLD)
        win.addstr(0, len(header), usage)
        win.attroff(curses.color_pair(config.Theme.PAIR_HEADER_BG))

        # --- 1. Pending Items (Standard View) ---
        display_list = []
        for idx, domain in enumerate(pending_list):
            state = self.ctx.workspace.get(domain, "NONE")
            is_selected = domain in self.ctx.selection
            marker = ">" if is_selected else ("*" if state != "NONE" else " ")
            
            # Colors
            if is_selected: 
                line_color = 'SELECTED'
                id_color = 'SELECTED'
            else:
                line_color = 'DEFAULT'
                id_color = 'MUTED'
            
            state_color = self.colors.get(self.state_colors.get(state, 'MUTED'), self.colors['MUTED'])

            line = f"{marker} {idx+1:<3} [{state:^5}] {domain}"
            # Store tuple: (text, color_key, id_color_key, state_color_pair)
            display_list.append((line, line_color, id_color, state_color))

        # --- 2. Manual Selections (Items selected but NOT in pending) ---
        # Find domains in selection that are NOT in pending
        manual_selections = [d for d in self.ctx.selection if d not in pending_list]
        
        if manual_selections:
            display_list.append(("--- MANUAL SELECTION ---", 'WARN', 'WARN', self.colors['WARN']))
            for domain in manual_selections:
                state = self.ctx.workspace.get(domain, "NONE")
                state_color = self.colors.get(self.state_colors.get(state, 'MUTED'), self.colors['MUTED'])
                line = f"> ??? [{state:^5}] {domain}"
                display_list.append((line, 'SELECTED', 'SELECTED', state_color))

        if not display_list:
            win.addstr(2, 1, "No pending requests.", self.colors['OK'])
            win.refresh()
            return

        # --- DRAWING LOOP ---
        # Calculate list height considering the header
        list_h = h - 1
        total_rows = len(display_list)
        
        # Scroll Logic
        max_offset = max(0, total_rows - list_h)
        self.queue_offset = min(self.queue_offset, max_offset)
        
        visible_items = display_list[self.queue_offset : self.queue_offset + list_h]

        for i, (text, col_key, id_col_key, state_col_obj) in enumerate(visible_items):
            row_y = i + 1
            if row_y >= h: break

            # Need to parse the string to colorize parts or print whole?
            # For simplicity in this advanced view, let's print parts manually 
            # based on known offsets in the f-string above
            
            # Deconstruct line: "> 123 [STATE] domain"
            # Marker: index 0
            # ID: index 2-5
            # State: index 6-13
            # Domain: index 14+
            
            if "MANUAL SELECTION" in text:
                win.addstr(row_y, 1, text, self.colors[col_key] | curses.A_BOLD)
                continue

            marker = text[0]
            id_txt = text[2:5]
            tag_txt = text[6:13] # "[STATE]"
            dom_txt = text[14:]

            # Marker
            win.addstr(row_y, 0, f" {marker}", self.colors['NEON'] if marker == ">" else self.colors['WARN'])
            # ID
            win.addstr(row_y, 2, id_txt, self.colors[id_col_key])
            # Tag
            win.addstr(row_y, 6, tag_txt, state_col_obj)
            # Domain
            dom_attr = curses.A_BOLD if col_key == 'SELECTED' else curses.A_NORMAL
            win.addstr(row_y, 14, dom_txt, self.colors['DEFAULT'] | dom_attr)

        if self.queue_offset > 0: win.addstr(1, w-6, "[UP]", curses.color_pair(config.Theme.PAIR_HEADER_BG))
        if self.queue_offset < max_offset: win.addstr(h-1, w-6, "[DN]", curses.color_pair(config.Theme.PAIR_HEADER_BG))

        win.refresh()

    def draw_monitor(self, win):
        h, w = win.getmaxyx()
        win.erase()
        
        # 4 Columns now
        col_w = w // 4
        
        headers_info = [
            ("TEMPORARY", config.Theme.PAIR_MON_HEADER_TEMP),
            ("ONCE",      config.Theme.PAIR_MON_HEADER_ONCE),
            ("PERMANENT", config.Theme.PAIR_MON_HEADER_PERM),
            ("BLOCKED",   config.Theme.PAIR_MON_HEADER_BLOCK) # <--- New Column
        ]
        
        with self.ctx.storage.lock:
            data_cols = [
                sorted([f"{d} ({int(exp - time.time())}s)" for d, exp in self.ctx.storage.temporary.items()]),
                sorted(list(self.ctx.storage.allow_once)),
                sorted(list(self.ctx.storage.permanent)),
                sorted(list(self.ctx.storage.blocked)) # <--- New Data
            ]

        # Extend monitor offsets if needed (in case it was length 3)
        if len(self.monitor_offsets) < 4:
            self.monitor_offsets.append(0)

        for i in range(4):
            x = i * col_w
            is_active = (i == self.monitor_col_idx)
            
            label, color_id = headers_info[i]
            items = data_cols[i]
            header_txt = f"{label} ({len(items)})"
            
            if is_active:
                style = curses.color_pair(color_id) | curses.A_REVERSE | curses.A_BOLD
            else:
                style = curses.color_pair(color_id) | curses.A_BOLD

            win.addstr(0, x, f"{header_txt[:col_w-1]:^{col_w}}", style)
            if i < 3: win.vline(0, x + col_w - 1, curses.ACS_VLINE, h)
            
            offset = self.monitor_offsets[i]
            visible_items = items[offset : offset + (h-1)]
            for r_idx, item in enumerate(visible_items):
                win.addstr(r_idx + 1, x, str(item)[:col_w-2], self.colors['DEFAULT'])
        win.refresh()

    def draw_redirections(self, win):
        h, w = win.getmaxyx()
        win.erase()
        
        with self.ctx.storage.lock:
            # Sort by Source Domain
            redirs = sorted(self.ctx.storage.redirections.items())
            
        header = f" TOTAL: {len(redirs)} | Add: 'r src target' | Del: 'ur src' "
        win.addstr(0, 0, header, curses.color_pair(config.Theme.PAIR_HEADER_BG))
        
        if not redirs:
            win.addstr(2, 1, "No custom redirections.", self.colors['OK'])
            win.refresh()
            return
            
        # Draw List
        # Format:  Source  -->  Target
        
        # Calculate padding
        max_src_len = 30
        
        for idx, (src, target) in enumerate(redirs):
            row_y = idx + 1
            if row_y >= h: break
            
            # Draw Source
            win.addstr(row_y, 1, f"{src:<{max_src_len}}", self.colors['CYAN'])
            
            # Draw Arrow
            arrow = "  -->  "
            win.addstr(row_y, 1 + max_src_len, arrow, curses.color_pair(config.Theme.PAIR_REDIRECT_ARROW))
            
            # Draw Target (Color depends on if it looks like IP)
            is_ip = target.replace('.', '').isdigit() # Simple check
            t_color = self.colors['OK'] if is_ip else self.colors['WARN']
            
            win.addstr(row_y, 1 + max_src_len + len(arrow), target, t_color)
            
        win.refresh()

    def _draw_generic_list(self, win, data_list, offset, start_y=0):
        h, w = win.getmaxyx()
        list_h = h - start_y
        total = len(data_list)
        if total == 0 or list_h <= 0: return

        is_reverse_stack = (self.ctx.ui_tab in [0, 3]) 
        
        if is_reverse_stack:
            max_offset = max(0, total - list_h)
            safe_offset = min(offset, max_offset)
            end_idx = total - safe_offset
            start_idx = max(0, end_idx - list_h)
            lines = data_list[start_idx : end_idx]
            if safe_offset > 0: win.addstr(start_y, w-6, "[UP]", curses.color_pair(config.Theme.PAIR_HEADER_BG))
        else:
            max_offset = max(0, total - list_h)
            safe_offset = min(offset, max_offset)
            lines = data_list[safe_offset : safe_offset + list_h]
            if safe_offset < max_offset: win.addstr(h-1, w-6, "[DN]", curses.color_pair(config.Theme.PAIR_HEADER_BG))

        for idx, (text, col_type) in enumerate(lines):
            draw_y = idx + start_y
            if draw_y >= h: break
            # If col_type is string (from logic), map to pair. If it's int (SELECTED), use it.
            if isinstance(col_type, str):
                color = self.colors.get(col_type, curses.color_pair(1))
            else:
                color = col_type # It's already a pair (e.g. SELECTED from draw_queue logic fix needed)

            win.addstr(draw_y, 0, text[:w-1], color)

    def main_loop(self, stdscr):
            self.init_colors()
            stdscr.nodelay(True)
            curses.curs_set(1)

            while True:
                try:
                    # 1. Get current dimensions
                    h, w = stdscr.getmaxyx()

                    # 2. Check Minimum Size (Prevent crashes on tiny windows)
                    if h < 10 or w < 40:
                        stdscr.erase()
                        try:
                            stdscr.addstr(0, 0, "Terminal too small!")
                            stdscr.addstr(1, 0, f"Current: {w}x{h}")
                            stdscr.addstr(2, 0, "Min:     40x10")
                        except curses.error:
                            pass
                        stdscr.refresh()
                        time.sleep(0.5)
                        continue

                    # 3. Create/Resize Body Window dynamically
                    # This ensures the inner window always matches the terminal size
                    # Header = 1 line (y=0)
                    # Footer = 1 line (y=h-1)
                    # Body   = h - 2 lines, starting at y=1
                    body_h = h - 2
                    body_win = curses.newwin(body_h, w, 1, 0)

                    # 4. Draw Components
                    self.draw_header(stdscr)
                    
                    tab = self.ctx.ui_tab
                    if tab == 0: self.draw_console(body_win)
                    elif tab == 1: self.draw_monitor(body_win)
                    elif tab == 2: self.draw_queue(body_win)
                    elif tab == 3: self.draw_logs(body_win)
                    elif tab == 4: self.draw_redirections(body_win)
                    elif tab == 5: self.draw_records(body_win)

                    
                    body_win.refresh()

                    # 5. Draw Footer
                    stdscr.move(h-1, 0)
                    stdscr.clrtoeol()
                    stdscr.addstr(h-1, 0, " CMD > ", curses.color_pair(config.Theme.PAIR_INPUT_PROMPT))
                    # Safe truncate input to prevent wrapping crash
                    max_input_len = w - 8
                    display_input = self.input_buffer[-max_input_len:] if len(self.input_buffer) > max_input_len else self.input_buffer
                    stdscr.addstr(h-1, 7, display_input)

                    # 6. Input Handling
                    key = stdscr.getch()

                    if key == curses.KEY_RESIZE:
                        # Curses has already updated internal structures, 
                        # loop will recalculate h/w at top
                        continue

                    if key == curses.ERR:
                        time.sleep(0.05)
                        continue

                    # --- KEY HANDLING ---
                    if key == curses.KEY_F1: self.ctx.ui_tab = 0
                    elif key == curses.KEY_F2: self.ctx.ui_tab = 1
                    elif key == curses.KEY_F3: self.ctx.ui_tab = 2
                    elif key == curses.KEY_F4: self.ctx.ui_tab = 3
                    elif key == curses.KEY_F5: self.ctx.ui_tab = 4
                    elif key == curses.KEY_F6: self.ctx.ui_tab = 5
                    
                    elif key == curses.KEY_PPAGE:
                        if tab == 0: self.console_offset += 10
                        elif tab == 1: self.monitor_offsets[self.monitor_col_idx] = max(0, self.monitor_offsets[self.monitor_col_idx] - 10)
                        elif tab == 2: self.queue_offset = max(0, self.queue_offset - 10)
                        elif tab == 3: self.logs_offset += 10
                        if tab == 5: self.records_offset += 10

                    elif key == curses.KEY_NPAGE:
                        if tab == 0: self.console_offset = max(0, self.console_offset - 10)
                        elif tab == 1: self.monitor_offsets[self.monitor_col_idx] += 10
                        elif tab == 2: self.queue_offset += 10
                        elif tab == 3: self.logs_offset = max(0, self.logs_offset - 10)
                        if tab == 5: self.records_offset += 10

                    elif tab == 1 and key == curses.KEY_LEFT: self.monitor_col_idx = max(0, self.monitor_col_idx - 1)
                    elif tab == 1 and key == curses.KEY_RIGHT: self.monitor_col_idx = min(3, self.monitor_col_idx + 1)
                    elif tab == 1 and key == curses.KEY_UP: self.monitor_offsets[self.monitor_col_idx] = max(0, self.monitor_offsets[self.monitor_col_idx] - 1)
                    elif tab == 1 and key == curses.KEY_DOWN: self.monitor_offsets[self.monitor_col_idx] += 1
                    
                    elif key == curses.KEY_UP and tab in [0, 3, 5]: # records uses reverse stack (list) logic?
                        # Actually draw_records uses generic_list starting at y=1
                        # Usually standard lists (Queue, Redirects, Records) use logic:
                        # UP = decrease offset. DOWN = increase offset.
                        if tab == 0: self.console_offset += 1
                        elif tab == 3: self.logs_offset += 1
                        elif tab == 5: self.records_offset = max(0, self.records_offset - 1) # Standard
                    elif key == curses.KEY_DOWN and tab in [0, 3, 5]:
                        if tab == 0: self.console_offset = max(0, self.console_offset - 1)
                        elif tab == 3: self.logs_offset = max(0, self.logs_offset - 1)
                        elif tab == 5: self.records_offset += 1 # Standard

                    elif tab == 2 and key == curses.KEY_UP: self.queue_offset = max(0, self.queue_offset - 1)
                    elif tab == 2 and key == curses.KEY_DOWN: self.queue_offset += 1

                    elif key == 10: # Enter
                        if self.input_buffer:
                            if self.ctx.ui_tab not in [0, 2]: self.ctx.ui_tab = 0
                            self.ctx.print(f"> {self.input_buffer}", 'MUTED')
                            self.process_command(self.input_buffer)
                            self.input_buffer = ""
                            self.console_offset = 0
                    elif key == 127 or key == 263: self.input_buffer = self.input_buffer[:-1]
                    elif 32 <= key <= 126: self.input_buffer += chr(key)

                except curses.error:
                    # If a crash happens during drawing (resize race condition),
                    # ignore it and redraw next frame
                    pass
                except KeyboardInterrupt:
                    break

    def run(self):
        wrapper(self.main_loop)
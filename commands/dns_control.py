from .base import BaseCommand

class QueueCommand(BaseCommand):
    def __init__(self): super().__init__("Queue", ["q", "ls"], "Switch to Queue Tab")
    def execute(self, ctx, args):
        ctx.ui_tab = 2 
        ctx.print("Switched to Queue Tab.", 'OK')

class SelectCommand(BaseCommand):
    def __init__(self): 
        super().__init__("Select", ["s"], "Select domains by ID or Name (e.g. 's 1 google.com')")

    def execute(self, ctx, args):
        # 1. Get Pending List for ID lookup
        with ctx.storage.lock:
            pending = sorted(list(ctx.storage.pending))
        
        # 2. Handle Empty/All
        if not args:
            ctx.selection.clear()
            ctx.print("Selection cleared.", 'MUTED')
            return

        if 'all' in args:
            ctx.selection = set(pending)
            ctx.print(f"Selected all {len(pending)} pending domains.", 'CYAN')
            return

        # 3. Process Arguments
        added_count = 0
        
        for arg in args:
            if arg.isdigit():
                # It's an ID from the Queue
                idx = int(arg) - 1
                if 0 <= idx < len(pending):
                    ctx.selection.add(pending[idx])
                    added_count += 1
            else:
                # It's a Domain Name (string)
                # Allow selecting it even if it's not in pending (e.g. to modify a Blocked domain)
                clean_domain = arg.rstrip('.')
                if clean_domain:
                    ctx.selection.add(clean_domain)
                    added_count += 1
        
        ctx.print(f"Selected {added_count} items (Total: {len(ctx.selection)}).", 'CYAN')
        ctx.print("Use: p (Perm), b (Block), t (Temp), o (Once), rm (Remove)", 'WARN')

class CheckConfigCommand(BaseCommand):
    def __init__(self): super().__init__("Check Config", ["cc"], "View staged workspace")
    def execute(self, ctx, args):
        if not ctx.workspace: return ctx.print("Workspace empty.", 'WARN')
        ctx.print(f"Workspace has {len(ctx.workspace)} items.", 'CYAN')

class ApplyCommand(BaseCommand):
    def __init__(self): super().__init__("Apply", ["a"], "Commit workspace")
    def execute(self, ctx, args):
        if ctx.ui_tab != 2:
            ctx.print("Error: Go to QUEUE tab [F3] to apply.", 'ERR')
            return

        if not ctx.workspace: 
            return ctx.print("Nothing to apply.", 'WARN')
        
        c = len(ctx.workspace)
        for d, a in ctx.workspace.items(): 
            ctx.storage.commit_action(d, a)
        
        # Cleanup
        ctx.workspace.clear()
        ctx.selection.clear() # Clear selection as domains are gone
        ctx.print(f"Applied rules for {c} domains.", 'OK')

class DitchCommand(BaseCommand):
    def __init__(self): super().__init__("Ditch", ["d", "ditch", "reset"], "Clear workspace")
    def execute(self, ctx, args):
        ctx.workspace.clear()
        ctx.selection.clear() # Clear selection too
        ctx.print("Workspace and selection discarded.", 'WARN')

class ClearQueueCommand(BaseCommand):
    def __init__(self): super().__init__("Clear", ["clear"], "Flush pending queue")
    def execute(self, ctx, args):
        ctx.storage.clear_pending()
        ctx.selection.clear()
        ctx.print("Queue cleared.", 'WARN')

class LogsCommand(BaseCommand):
    def __init__(self): super().__init__("Logs", ["logs"], "Switch to Logs Tab")
    def execute(self, ctx, args):
        ctx.ui_tab = 3
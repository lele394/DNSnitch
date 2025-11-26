from .base import BaseCommand
import config

class ModeCommand(BaseCommand):
    def __init__(self):
        super().__init__("Mode", ["mode", "m"], "Switch Mode: default, record, record_bl")

    def execute(self, ctx, args):
        if not args:
            ctx.print(f"Current Mode: {ctx.storage.mode}", 'CYAN')
            ctx.print("Usage: m [dft|rec|rbl]", 'MUTED')
            return
        
        arg = args[0].lower()
        if arg in ['dft', 'default']:
            ctx.storage.set_mode(config.MODE_DEFAULT)
            ctx.print("Switched to DEFAULT (Deny All)", 'OK')
        elif arg in ['rec', 'record']:
            ctx.storage.set_mode(config.MODE_RECORD)
            ctx.print("Switched to RECORD (Allow All + Log)", 'WARN')
        elif arg in ['rbl', 'record_bl']:
            ctx.storage.set_mode(config.MODE_RECORD_BL)
            ctx.print("Switched to RECORD_BL (Allow + Log + Enforce Block)", 'WARN')
        else:
            ctx.print("Unknown mode. Use: dft, rec, rbl", 'ERR')

class ClearRecordsCommand(BaseCommand):
    def __init__(self):
        super().__init__("Clear Records", ["crec"], "Clear the recorded domains list")
    
    def execute(self, ctx, args):
        ctx.storage.clear_records()
        ctx.print("Recorded domains cleared.", 'OK')

class RecordsTabCommand(BaseCommand):
    def __init__(self):
        super().__init__("Records Tab", ["recs"], "Switch to Records Tab")
    
    def execute(self, ctx, args):
        ctx.ui_tab = 4
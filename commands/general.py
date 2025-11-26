from .base import BaseCommand

class HelpCommand(BaseCommand):
    def __init__(self, registry):
        super().__init__("Help", ["help", "?"], "List commands")
        self.registry = registry

    def execute(self, ctx, args):
        ctx.print("AVAILABLE COMMANDS:", 'OK')
        
        # Filter duplicates: Multiple triggers point to same object instance
        # We use id() to track unique instances
        seen_ids = set()
        unique_cmds = []
        
        # Sort by name for neatness
        all_cmds = sorted(self.registry.values(), key=lambda c: c.name)
        
        for cmd in all_cmds:
            if id(cmd) not in seen_ids:
                unique_cmds.append(cmd)
                seen_ids.add(id(cmd))

        for cmd in unique_cmds:
            triggers = ", ".join(cmd.triggers)
            # Dynamic padding based on trigger length
            ctx.print(f"  {triggers:<25} : {cmd.short_desc}", 'CYAN')

class ExitCommand(BaseCommand):
    def __init__(self):
        super().__init__("Exit", ["exit", "quit"], "Stop server")

    def execute(self, ctx, args):
        raise KeyboardInterrupt
from .base import BaseCommand

class RedirectCommand(BaseCommand):
    def __init__(self):
        super().__init__("Redirect", ["redirect", "r"], "Bind domain to IP/Domain (e.g. 'r loc.com 127.0.0.1')")

    def execute(self, ctx, args):
        if len(args) < 2:
            ctx.print("Usage: redirect <source_domain> <target_ip_or_domain>", 'ERR')
            return
        
        source = args[0]
        target = args[1]
        
        ctx.storage.add_redirection(source, target)
        ctx.print(f"Redirected {source} -> {target}", 'OK')

class UnredirectCommand(BaseCommand):
    def __init__(self):
        super().__init__("Unredirect", ["unredirect", "ur"], "Remove a redirection")

    def execute(self, ctx, args):
        if not args:
            ctx.print("Usage: unredirect <source_domain>", 'ERR')
            return
        
        source = args[0]
        ctx.storage.remove_redirection(source)
        ctx.print(f"Removed redirection for {source}", 'WARN')
from .base import CommandContext
from .general import HelpCommand, ExitCommand
from .dns_control import QueueCommand, SelectCommand, CheckConfigCommand, ApplyCommand, ClearQueueCommand, LogsCommand, DitchCommand
from .redirection import RedirectCommand, UnredirectCommand
from .modes import ModeCommand, ClearRecordsCommand, RecordsTabCommand

def register_all_commands(registry):
    """
    Helper to instantiate and register all commands into the provided dictionary.
    """
    def reg(cmd):
        for t in cmd.triggers: registry[t] = cmd

    # Pass registry to HelpCommand so it can inspect others
    reg(HelpCommand(registry))
    
    reg(QueueCommand())
    reg(SelectCommand())
    reg(CheckConfigCommand())
    reg(ApplyCommand())
    reg(DitchCommand())
    reg(ClearQueueCommand())
    reg(RedirectCommand())
    reg(UnredirectCommand())
    reg(LogsCommand())
    reg(ModeCommand())
    reg(ClearRecordsCommand())
    reg(RecordsTabCommand())
    reg(ExitCommand())
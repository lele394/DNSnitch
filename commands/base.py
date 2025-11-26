from abc import ABC, abstractmethod

class CommandContext:
    def __init__(self, storage):
        self.storage = storage
        self.workspace = {}
        self.console_buffer = [] 
        self.ui_tab = 0
        
        # New: Persistent Selection (Set of domains)
        self.selection = set()

    def print(self, text, color='DEFAULT'):
        for line in text.split('\n'):
            self.console_buffer.append((line, color))

    def clear_console(self):
        self.console_buffer = []

class BaseCommand(ABC):
    def __init__(self, name, triggers, short_desc):
        self.name = name; self.triggers = triggers; self.short_desc = short_desc

    @abstractmethod
    def execute(self, ctx: CommandContext, args: list):
        pass
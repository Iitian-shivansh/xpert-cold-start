"""The real pipeline. For now it is just the naive solution; stages replace it one by one.

Each stage added here should repair or drop its own bad items (plan 4.7), not rely on the
whole-output fallback in __main__, which throws away every stage's work at once.
"""
from . import naive


def build(chats, messages, seed):
    return naive.build(chats, messages, seed)

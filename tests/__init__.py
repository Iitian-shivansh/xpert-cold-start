import os

# Tests never call a real LLM, even when .env has been sourced into the shell.
os.environ["COLDSTART_LLM"] = "0"

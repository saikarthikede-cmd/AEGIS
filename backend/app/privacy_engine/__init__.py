"""Privacy engine: local detection, redaction, tokenization and reporting.

Nothing in this package performs network I/O or calls an LLM. Detection is
deterministic so it can be tested and reasoned about; an LLM may later *suggest*
sensitivity but never authorize disclosure (ADR-007).
"""

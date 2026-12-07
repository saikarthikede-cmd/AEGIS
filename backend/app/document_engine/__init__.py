"""Document ingestion package.

This package owns the untrusted-content boundary: uploaded files are validated,
stored encrypted, parsed locally, and tracked through an explicit status
lifecycle. No document content is ever stored in SQLite and nothing leaves the
machine.
"""

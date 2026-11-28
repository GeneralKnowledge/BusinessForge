"""Draft a version-0 business profile from a business's public website.

Stages (docs/spec.md, "Extraction"):

1. fetch.py   polite, guarded fetching (robots.txt, no private addresses, size and page limits)
2. parse.py   what the page already structures: schema.org JSON-LD, meta tags, theme colour
3. draft.py   a profile with a source and method on every value, nothing verified
4. (later)    a language model fills the rest from page text, citing its source page

A person then reviews every unverified value. Page content is data, never instructions.
"""

__version__ = "0.1.0"

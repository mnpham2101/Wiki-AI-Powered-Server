"""Test package marker for backend integration and unit tests.

This makes the test modules importable as a package, allowing relative imports such as
`from ..ingestion.helpers import make_pdf` to resolve correctly during pytest collection.
"""

"""Loaded by pytest before every test file: tests never touch the real database or send real emails,
even when a single file is run alone."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["ADMIN_TOKEN"] = "secret"
os.environ["STAFF_EMAIL"] = "admin@ecole.ma"
os.environ["SMTP_HOST"] = ""

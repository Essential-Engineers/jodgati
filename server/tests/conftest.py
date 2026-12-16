import os
import tempfile

os.environ.setdefault("PARTNEAR_DATA", tempfile.mkdtemp(prefix="partnear-test-"))
os.environ.setdefault("PARTNEAR_FIXTURES_ONLY", "1")

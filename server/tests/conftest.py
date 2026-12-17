import os
import tempfile

os.environ.setdefault("JODGATI_DATA", tempfile.mkdtemp(prefix="jodgati-test-"))
os.environ.setdefault("JODGATI_FIXTURES_ONLY", "1")

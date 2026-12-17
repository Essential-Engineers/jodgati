import os
import tempfile

os.environ.setdefault("YANTRASETU_DATA", tempfile.mkdtemp(prefix="yantrasetu-test-"))
os.environ.setdefault("YANTRASETU_FIXTURES_ONLY", "1")

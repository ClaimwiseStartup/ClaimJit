import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "backend"))

# Tests never call the real AI service: a fake key passes the startup check and
# tests replace parse_clinical_note.
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-test-not-a-real-key"
os.environ["ALLOWED_ORIGINS"] = "https://claim-jit.vercel.app"
os.environ["RATE_LIMIT_ANALYZE_PER_HOUR"] = "1000"
os.environ["RATE_LIMIT_VALIDATE_PER_MINUTE"] = "1000"

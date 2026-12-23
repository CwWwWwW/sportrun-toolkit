from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from sportrun.redaction import mask_text, redact_obj

samples = [
    '{"access_token":"synthetic-token","status":"ok","nested":{"phone":"13800000000"}}',
    'GET https://example.invalid/path?token=synthetic-value&status=200',
    'Authorization: Bearer synthetic-value',
    'ordinary diagnostic message with no credentials',
]
result = 0
for i in range(3000):
    result += len(mask_text(samples[i % len(samples)]))
    result += len(str(redact_obj({"status": "ok", "access_token": "synthetic-value", "items": [i % 10]})))
print(result)

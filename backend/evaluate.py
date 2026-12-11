import json
import urllib.request
import urllib.error
from pathlib import Path

API = "http://127.0.0.1:8000/api/evaluate"
payload = json.dumps({"top_k": 5}).encode("utf-8")
request = urllib.request.Request(API, data=payload, headers={"Content-Type":"application/json"}, method="POST")
try:
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.loads(response.read().decode("utf-8"))
    output = Path(__file__).parent / "evaluation" / "latest_report.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k != "details"}, ensure_ascii=False, indent=2))
    print(f"\nFull report: {output}")
except urllib.error.URLError as exc:
    print("API çalışmıyor. Önce uvicorn main:app --reload --port 8000 komutunu çalıştırın.")
    raise SystemExit(1)

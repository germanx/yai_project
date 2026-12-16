
import json
from pathlib import Path

out = Path("logs/eval_api.txt")

def load_logs_jsonl(pattern: str = "trace_*.jsonl", folder: str | Path = "logs") -> list[dict]:
    rows = []
    for path in sorted(Path(folder).glob(pattern)):
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if isinstance(obj, dict):
                    obj.setdefault("_file", path.name)
                rows.append(obj)
    return rows

rows = load_logs_jsonl("trace_m*.jsonl")
rows = [r for r in rows if r['event'] == 'api_call']
rows_bad = [r for r in rows if r['status'] != 200]
rows_bad_3 = [r for r in rows if r['status'] != 200 and r['attempt'] == 3]

with out.open("a", encoding="utf-8") as f:
    f.write(f'\nTotal API calls: {len(rows)}')
    f.write(f'\nAPI calls per request: {round(len(rows)/24, 2)}')

    f.write(f'\nBad API calls: {len(rows_bad)}')
    f.write(f'\nErrors: {round(len(rows_bad)/len(rows), 2)}')
    f.write(f'\nBad API calls with retries: {len(rows_bad_3)}')
    
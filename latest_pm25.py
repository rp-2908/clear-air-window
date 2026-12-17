import os, json, time, urllib.request
from datetime import datetime, timezone

KEY = os.environ["OPENAQ_API_KEY"]
BASE = "https://api.openaq.org/v3"

def get(path):
    req = urllib.request.Request(BASE + path, headers={"X-API-Key": KEY})
    return json.load(urllib.request.urlopen(req))

locs = get("/locations?coordinates=23.0225,72.5714&radius=25000&parameters_id=2&limit=100")["results"]
now = datetime.now(timezone.utc)
rows = []
for loc in locs:
    pm25_ids = {s["id"] for s in loc.get("sensors", [])
                if s.get("parameter", {}).get("id") == 2}
    for r in get(f"/locations/{loc['id']}/latest")["results"]:
        if r.get("sensorsId") in pm25_ids:
            t = datetime.fromisoformat(r["datetime"]["utc"].replace("Z", "+00:00"))
            age_h = round((now - t).total_seconds() / 3600, 1)
            rows.append((loc["id"], loc["name"], r["value"], age_h))
    time.sleep(1.1)

for row in sorted(rows, key=lambda x: x[3]):
    print(row)
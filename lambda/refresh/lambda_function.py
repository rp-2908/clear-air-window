import os, json, time, urllib.request
from decimal import Decimal
from datetime import datetime, timezone
import boto3

KEY = os.environ["OPENAQ_API_KEY"]
BASE = "https://api.openaq.org/v3"
table = boto3.resource("dynamodb").Table("clear-air-readings")

def get(path):
    req = urllib.request.Request(BASE + path, headers={"X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)

def lambda_handler(event, context):
    locs = get("/locations?coordinates=23.0225,72.5714&radius=25000&parameters_id=2&limit=100")["results"]
    saved = 0
    for loc in locs:
        pm25_ids = {s["id"] for s in loc.get("sensors", [])
                    if s.get("parameter", {}).get("id") == 2}
        if not pm25_ids:
            continue
        for r in get(f"/locations/{loc['id']}/latest")["results"]:
            if r.get("sensorsId") in pm25_ids:
                table.put_item(Item={
                    "station_id": str(loc["id"]),
                    "name": loc["name"],
                    "lat": Decimal(str(loc["coordinates"]["latitude"])),
                    "lon": Decimal(str(loc["coordinates"]["longitude"])),
                    "pm25": Decimal(str(r["value"])),
                    "observed_at": r["datetime"]["utc"],
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                })
                saved += 1
        time.sleep(0.5)
    return {"saved": saved}
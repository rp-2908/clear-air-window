import os
import json
import math
import time
import urllib.request
from datetime import datetime, timezone

if os.path.exists(".env"):
    with open(".env") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

KEY = os.environ["OPENAQ_API_KEY"]
BASE = "https://api.openaq.org/v3"

MAX_AGE_HOURS = 48.0      # Drop dead stations older than 48h
STALE_HOURS = 4.0         # Flag readings older than 4h as stale
DIST_DECAY_KM = 5.0       # Distance weight halves roughly every 3.5 km
AGE_DECAY_H = 3.0         # Time weight decays over ~3 hours

def get(path):
    req = urllib.request.Request(BASE + path, headers={"X-API-Key": KEY})
    return json.load(urllib.request.urlopen(req))

def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(a))

def cpcb_category(pm25):
    # CPCB India 24-hr PM2.5 breakpoints (ug/m3)
    if pm25 <= 30:
        return "Good"
    elif pm25 <= 60:
        return "Satisfactory"
    elif pm25 <= 90:
        return "Moderate"
    elif pm25 <= 120:
        return "Poor"
    elif pm25 <= 250:
        return "Very Poor"
    else:
        return "Severe"

def fetch_stations():
    locs = get("/locations?coordinates=23.0225,72.5714&radius=25000&parameters_id=2&limit=100")["results"]
    now = datetime.now(timezone.utc)
    stations = []
    for loc in locs:
        pm25_ids = {s["id"] for s in loc.get("sensors", []) if s.get("parameter", {}).get("id") == 2}
        if not pm25_ids:
            continue
        latest = get(f"/locations/{loc['id']}/latest")["results"]
        for r in latest:
            if r.get("sensorsId") in pm25_ids:
                t = datetime.fromisoformat(r["datetime"]["utc"].replace("Z", "+00:00"))
                age_h = (now - t).total_seconds() / 3600.0
                if age_h <= MAX_AGE_HOURS:
                    stations.append({
                        "id": loc["id"],
                        "name": loc["name"],
                        "lat": loc["coordinates"]["latitude"],
                        "lon": loc["coordinates"]["longitude"],
                        "pm25": r["value"],
                        "age_h": round(age_h, 1),
                    })
        time.sleep(0.5)  # stay well under OpenAQ rate limits
    return stations

def score_grounds(grounds, stations):
    results = []
    for g in grounds:
        weighted_sum = 0.0
        total_weight = 0.0
        nearest_any = None
        nearest_fresh = None

        for s in stations:
            dist = haversine_km(g["lat"], g["lon"], s["lat"], s["lon"])
            weight = math.exp(-dist / DIST_DECAY_KM) * math.exp(-s["age_h"] / AGE_DECAY_H)
            weighted_sum += s["pm25"] * weight
            total_weight += weight

            info = {"name": s["name"], "dist_km": round(dist, 2),
                    "age_h": s["age_h"], "pm25": s["pm25"]}
            if nearest_any is None or dist < nearest_any["dist_km"]:
                nearest_any = info
            if s["age_h"] <= STALE_HOURS and (nearest_fresh is None or dist < nearest_fresh["dist_km"]):
                nearest_fresh = info

        if total_weight == 0:
            results.append({"ground": g["name"], "status": "no_data"})
            continue

        est_pm25 = round(weighted_sum / total_weight, 1)

        if nearest_fresh is None:
            confidence = "Low"
        elif total_weight >= 0.8 and nearest_fresh["dist_km"] <= 4.0:
            confidence = "High"
        elif total_weight >= 0.3 and nearest_fresh["dist_km"] <= 8.0:
            confidence = "Medium"
        else:
            confidence = "Low"

        if nearest_fresh:
            why = (f"Nearest fresh station: {nearest_fresh['name']}, "
                   f"{nearest_fresh['dist_km']} km away, {nearest_fresh['age_h']}h old.")
        else:
            why = "No recent station nearby."
        if nearest_any["age_h"] > STALE_HOURS:
            why += (f" A closer station ({nearest_any['name']}, {nearest_any['dist_km']} km) "
                    f"last reported {nearest_any['age_h']}h ago, so it counts for less.")

        results.append({
            "ground": g["name"],
            "est_pm25": est_pm25,
            "aqi_label": cpcb_category(est_pm25),
            "confidence": confidence,
            "total_weight": round(total_weight, 2),
            "nearest_station": nearest_fresh["name"] if nearest_fresh else None,
            "nearest_dist_km": nearest_fresh["dist_km"] if nearest_fresh else None,
            "nearest_age_h": nearest_fresh["age_h"] if nearest_fresh else None,
            "why": why,
        })

    return sorted(results, key=lambda x: x.get("est_pm25", 999))

if __name__ == "__main__":
    with open("grounds.json", "r") as f:
        grounds = json.load(f)["grounds"]

    print("Fetching live PM2.5 readings from OpenAQ...")
    stations = fetch_stations()
    print(f"Active stations kept (<={MAX_AGE_HOURS}h old): {len(stations)}\n")

    scored = score_grounds(grounds, stations)
    for rank, r in enumerate(scored, 1):
        if r.get("status") == "no_data":
            print(f"{rank}. {r['ground']}: no data\n")
            continue
        print(f"{rank}. {r['ground']}")
        print(f"   PM2.5: {r['est_pm25']} ({r['aqi_label']}) | Confidence: {r['confidence']} (weight {r['total_weight']})")
        print(f"   Why: {r['why']}\n")
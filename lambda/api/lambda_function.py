import json, math
from datetime import datetime, timezone
import boto3

table = boto3.resource("dynamodb").Table("clear-air-readings")

GROUNDS = [
    {"id": "motera", "name": "Narendra Modi Stadium (Motera)", "lat": 23.091787, "lon": 72.597347},
    {"id": "iima", "name": "IIM Ahmedabad Cricket Ground", "lat": 23.031691, "lon": 72.537414},
    {"id": "gujarat_university", "name": "Gujarat University Cricket Ground", "lat": 23.039742, "lon": 72.546313},
    {"id": "sunrise_shela", "name": "Sunrise Cricket Ground (Shela)", "lat": 23.011144, "lon": 72.457079},
    {"id": "swagat_medra", "name": "Swagat Cricket Ground (Medra)", "lat": 23.125271, "lon": 72.703421},
    {"id": "nirma_university", "name": "Nirma University Cricket Ground", "lat": 23.127590, "lon": 72.546881},
    {"id": "sardar_patel_navrangpura", "name": "Sardar Patel Stadium (Navrangpura)", "lat": 23.042239, "lon": 72.564192},
]

MAX_AGE_HOURS = 48.0
STALE_HOURS = 4.0
DIST_DECAY_KM = 2.5
AGE_DECAY_H = 3.0

def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(a))

def cpcb_category(pm25):
    if pm25 <= 30: return "Good"
    if pm25 <= 60: return "Satisfactory"
    if pm25 <= 90: return "Moderate"
    if pm25 <= 120: return "Poor"
    if pm25 <= 250: return "Very Poor"
    return "Severe"

def load_stations():
    resp = table.scan()
    items = resp["Items"]
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items += resp["Items"]
    now = datetime.now(timezone.utc)
    out = []
    for it in items:
        t = datetime.fromisoformat(it["observed_at"].replace("Z", "+00:00"))
        out.append({
            "name": it["name"], "lat": float(it["lat"]), "lon": float(it["lon"]),
            "pm25": float(it["pm25"]),
            "age_h": round((now - t).total_seconds() / 3600.0, 1),
        })
    return out

def score_grounds(grounds, live, dead):
    results = []
    for g in grounds:
        weighted_sum = total_weight = 0.0
        nearest_any = nearest_fresh = None
        for s in live:
            dist = haversine_km(g["lat"], g["lon"], s["lat"], s["lon"])
            w = math.exp(-dist / DIST_DECAY_KM) * math.exp(-s["age_h"] / AGE_DECAY_H)
            weighted_sum += s["pm25"] * w
            total_weight += w
            info = {"name": s["name"], "dist_km": round(dist, 2),
                    "age_h": s["age_h"], "pm25": s["pm25"]}
            if nearest_any is None or dist < nearest_any["dist_km"]:
                nearest_any = info
            if s["age_h"] <= STALE_HOURS and (nearest_fresh is None or dist < nearest_fresh["dist_km"]):
                nearest_fresh = info

        if total_weight == 0:
            results.append({"id": g["id"], "ground": g["name"], "status": "no_data"})
            continue

        est = round(weighted_sum / total_weight, 1)

        if nearest_fresh is None:
            confidence = "Low"
        elif nearest_fresh["dist_km"] <= 2.0:
            confidence = "High"
        elif nearest_fresh["dist_km"] <= 5.0:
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

        dead_near = None
        for s in dead:
            d = haversine_km(g["lat"], g["lon"], s["lat"], s["lon"])
            if d <= 3.0 and (dead_near is None or d < dead_near[0]):
                dead_near = (d, s)
        if dead_near:
            why += (f" Ignored the monitoring station {dead_near[1]['name']} "
                    f"({round(dead_near[0], 1)} km away): it has not reported for "
                    f"{int(dead_near[1]['age_h'] / 24)} days.")

        results.append({
            "id": g["id"], "ground": g["name"], "est_pm25": est,
            "aqi_label": cpcb_category(est), "confidence": confidence,
            "nearest_fresh_km": nearest_fresh["dist_km"] if nearest_fresh else None,
            "nearest_fresh_age_h": nearest_fresh["age_h"] if nearest_fresh else None,
            "why": why,
        })
    return sorted(results, key=lambda x: x.get("est_pm25", 9999))

def lambda_handler(event, context):
    stations = load_stations()
    live = [s for s in stations if s["age_h"] <= MAX_AGE_HOURS]
    dead = [s for s in stations if s["age_h"] > MAX_AGE_HOURS]
    body = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "stations_used": len(live),
        "grounds": score_grounds(GROUNDS, live, dead),
    }
    return {"statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(body)}
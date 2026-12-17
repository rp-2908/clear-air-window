import os, json, urllib.request

KEY = os.environ["OPENAQ_API_KEY"]
url = ("https://api.openaq.org/v3/locations"
       "?coordinates=23.0225,72.5714&radius=25000&parameters_id=2&limit=100")
req = urllib.request.Request(url, headers={"X-API-Key": KEY})
data = json.load(urllib.request.urlopen(req))
print("stations found:", len(data["results"]))
for loc in data["results"]:
    print(loc["id"], loc["name"], loc["coordinates"], loc.get("datetimeLast"))
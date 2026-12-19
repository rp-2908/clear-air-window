# Clear Air Window

**Live site:** YOUR-AMPLIFY-URL
**Demo video:** YOUR-YOUTUBE-LINK

A winter smog guide for campus cricket captains in Ahmedabad. It compares nearby air-quality stations, shows how fresh each reading is, and ranks grounds by estimated PM2.5, with an honest confidence level for every estimate.

Built solo for Winter Hacks (Bharat Builds Tour, WeMakeDevs × AWS), December 2026.

## The problem

During winter smog, air quality changes a lot from one part of a city to another. A captain choosing where to practise has two problems:

- One ground may have a station next door, while another only has a distant reading.
- Some stations are stale, or stopped reporting long ago, and still show up on maps.

A single city-wide number hides all of this. Clear Air Window estimates each ground separately and says how much to trust the estimate.

## What it does

- Ranks 7 Ahmedabad cricket grounds from cleanest to dirtiest using live PM2.5 readings from OpenAQ.
- Shows a confidence level (High, Medium, Low) based on how close the nearest recent station is.
- Explains each result in one line: which station was used, how far away, and how old the reading is.
- Ignores dead stations (no reports for more than 48 hours) and says so when one is nearby. For example, the station at Sardar Patel Stadium last reported in August 2025, so it is skipped for the Navrangpura ground.
- Labels each estimate with India's CPCB categories (Good to Very Poor).

## Screenshots

![The live site](docs/screenshot-site.png)
![A ground with a dead station ignored](docs/screenshot-why.png)
![Readings stored in DynamoDB](docs/screenshot-dynamodb.png)
![Hourly EventBridge schedule](docs/screenshot-eventbridge.png)

## Architecture

```mermaid
flowchart LR
  EB[EventBridge<br/>every 60 min] --> R[Lambda: refresh]
  OA[OpenAQ API] --> R
  R --> DB[(DynamoDB<br/>latest readings)]
  DB --> A[Lambda: api<br/>scoring]
  A --> FU[Function URL]
  FU --> W[Web page on Amplify]
```

| AWS service | What it does here | Why it was chosen |
|---|---|---|
| EventBridge Scheduler | Triggers the refresh every 60 minutes | Updates data without anyone running code by hand |
| Lambda (`refresh`) | Fetches the latest PM2.5 reading for each station from OpenAQ and stores it | Runs only when triggered, so there is no server to manage |
| DynamoDB | Stores the latest reading per station | A Lambda forgets everything when it finishes, so readings need a store |
| Lambda (`api`) | Reads the table, scores each ground, returns JSON | Fast to run, and keeps scoring off the slow external API |
| Lambda Function URL | Public HTTPS address for the API | The simplest way to let a web page call the function |
| Amplify Hosting | Hosts the web page | Quick way to publish a static site |
| IAM | Gives each Lambda access to only the one table it needs | Limits the damage if something goes wrong |

Fetching and scoring are split on purpose. OpenAQ is rate-limited, so visitors never trigger a fetch. They only read from the table.

## How the estimate works

For each ground, every recent station gets a weight that shrinks with distance and age:

```
weight = exp(-distance_km / 2.5) × exp(-age_hours / 3)
estimate = weighted average of station PM2.5 values
```

- Stations older than 48 hours are dropped.
- A reading counts as fresh if it is at most 4 hours old.
- **Confidence** depends on the nearest fresh station: High within 2 km, Medium within 5 km, otherwise Low (also Low if no fresh station exists).
- If a closer station exists but is stale, the explanation says so and that it counts for less.
- PM2.5 is mapped to CPCB categories. CPCB's breakpoints are defined for 24-hour averages, so applying them to live readings is an approximation.

The scoring code is in `score.py` (local version) and `lambda/api/lambda_function.py` (deployed version).

## Run it locally

The local scripts use only Python's standard library, so there is nothing to install.

1. Get a free API key from OpenAQ (explore.openaq.org).
2. Create a `.env` file containing `OPENAQ_API_KEY=your_key_here` (it is git-ignored).
3. Run `python score.py`.

Grounds live in `grounds.json`. See `.env.example` for the expected variable.

## Repository layout

```
├── lambda/
│   ├── refresh/lambda_function.py   fetch from OpenAQ → DynamoDB
│   └── api/lambda_function.py       DynamoDB → scored JSON
├── web/index.html                   front end hosted on Amplify
├── score.py                         local version of the scoring logic
├── find_stations.py                 explore stations near a point
├── latest_pm25.py                   print latest PM2.5 per station
├── grounds.json                     the 7 grounds and their coordinates
└── docs/                            screenshots
```

## Security

- The OpenAQ key is stored as a Lambda environment variable and in a git-ignored `.env`. It is never committed.
- Each Lambda has an IAM policy limited to the single DynamoDB table.
- The Function URL is public and returns only public air-quality data.

## Limitations

- Data is only as fresh as the stations and the hourly refresh.
- The estimate is a distance-and-age weighted average, not a dispersion model. It does not separate reference monitors from low-cost sensors.
- The grounds list and city are fixed in the code.
- No history or trends yet.

## What I would build next

- A suggested best practice time, using the last few days of hourly readings.
- A tool for captains to add their own ground by dropping a pin.
- Alerts when a ground crosses a "Poor" threshold.

## AI tools used

I used Claude (Anthropic) as an assistant for planning, reviewing code, and debugging. I created the AWS account setup, deployed each service, and tested the system myself. EDIT THIS SECTION so it describes exactly what you did.
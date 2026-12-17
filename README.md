# Weather-Aware Truck Routing

A React + Django app that compares three truck routes for a trip and recommends the one with the least weather risk for the driver's load and departure time. US locations only for now.

* **Backend:** Django + Django REST Framework. Routing and geocoding use TomTom. Weather uses Open-Meteo (no key).
* **Frontend:** React + TypeScript + Vite. The map uses MapLibre GL with OpenFreeMap tiles (no key).
* Plan and design notes: [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md)

## Screenshots

**Clear weather.** Chicago, IL to Denver, CO with a 40,000 lb load. Every checkpoint on all three routes is Low risk, so the fastest route (Route 1) is recommended.

![Chicago to Denver: all three routes Low risk, fastest route recommended](images/best.png)

**One risky alternative.** Boise, ID to Portland, OR with a 45,000 lb load and a checkpoint every 50 miles. The route through central Oregon has a Severe checkpoint (red) and a Moderate one (yellow). The recommended route stays Low, and the card explains why: fewest Severe miles, then lowest average risk, then shortest travel time.

![Boise to Portland: a Severe checkpoint on a central Oregon alternative, recommended route is Low risk](images/moderate-route.png)

**Severe conditions with a heavy load.** San Francisco, CA to Salt Lake City, UT with an 80,000 lb load, heatmap at +10 hours. Wind and snow build over the Sierra Nevada. The selected route has a Severe checkpoint in Nevada, the fastest route has 50 miles of Moderate risk, and the recommended route (Route 1) is Low risk all the way.

![San Francisco to Salt Lake City: storm heatmap over the Sierra Nevada and a Severe checkpoint on one route](images/severe-route.png)
## Run locally

Requirements: Python 3.12+, Node 20+, and a free [TomTom API key](https://developer.tomtom.com) (Search and Routing APIs).

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then set TOMTOM_API_KEY
python manage.py runserver 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173, proxies /api to :8000
```

### Docker

One image holds both apps: the React build is compiled in a Node stage, then Django serves the API and the built app with gunicorn and WhiteNoise.

```powershell
# backend/.env must contain TOMTOM_API_KEY (and, for real deployments, DJANGO_SECRET_KEY)
docker compose up --build        # http://localhost:8000
```

Settings come from environment variables: `TOMTOM_API_KEY`, `DJANGO_SECRET_KEY` (required when `DEBUG=false`), `ALLOWED_HOSTS` (comma-separated public hostnames), `PORT` (default 8000). The container has a health check on `/api/health`.

Tests and checks:

```powershell
cd backend;  python -m pytest
cd frontend; npm run typecheck
```

Production build: `cd frontend; npm run build` writes to `backend/frontend_dist`, and Django serves it with WhiteNoise.

## How it works

1. **Routes.** TomTom truck routing (`travelMode=truck`, vehicle weight, departure time, traffic) returns the best route plus up to two alternatives.
2. **Checkpoints.** A checkpoint is placed at mile 0, every 10, 25 or 50 miles (default 25), and at the destination. Each checkpoint's ETA is the departure time plus TomTom's travel time to that point on the route (`extendedRouteRepresentation`), so it includes traffic and truck speeds.
3. **Weather at the ETA.** Open-Meteo hourly forecasts are read at the checkpoint's location and ETA. Wind is the sustained 10 m wind speed at the nearest hour. Rain (rain + showers) and snowfall are hourly totals, so the hour ending at or after the ETA is used.
4. **Risk.** Each checkpoint takes the worst of wind, rain and snow levels, after the load rules are applied to wind.
5. **Ranking.** Each checkpoint counts for the miles up to the next checkpoint. Routes are compared on: No Travel miles, Severe miles, High miles, distance-weighted average risk (Low 0 … No Travel 4), then travel time. The reason shown names the first criterion that separated the winner from the runner-up.
6. **Heatmap.** The server samples a grid along and beside all three routes and returns combined risk for departure + 0…48 hours in the same response. The slider only changes which hour the map layer reads, so there are no network calls while dragging.

### Risk rules as implemented

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25 to < 35 | 35 to < 45 | 45 to < 55 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10 to < 0.25 | 0.25 to < 0.50 | 0.50 to 1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5 to < 1.0 | 1.0 to < 2.0 | 2.0 to 3.0 | > 3.0 |

Load rules (wind only, never lower a level): 45 to < 55 mph with load over 30,000 lb is No Travel; 35 to < 45 mph with load over 40,000 lb is Severe.

## Assumptions and limitations

* Where ranges share an endpoint, the lower bound belongs to the higher level (rain 0.25 in/hr is High).
* The load entered is passed to TomTom as the vehicle weight.
* Driver rest breaks and hours-of-service rules are not modelled. ETAs are continuous driving time.
* Weather is sampled at checkpoints, so a storm between two checkpoints can be missed. Use a smaller interval or check the heatmap.
* Departure must be within the next 7 days. Checkpoints with no forecast are shown as "No data" and left out of risk miles.
* TomTom may return fewer than three routes for short trips.
* A route with any No Travel miles is ranked below routes without them and marked "Not drivable at this time".

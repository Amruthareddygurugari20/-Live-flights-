# OSINT Ops Center

A real-time open-source intelligence (OSINT) operational picture that fuses live geopolitical events, global flight tracking, and AI-generated intelligence briefs into a single map-centric dashboard.

Built as a portfolio project to demonstrate the full-stack data-fusion skills relevant to Forward Deployed Engineering roles.

---

## What it does

| Layer | Source | Description |
|---|---|---|
| Geopolitical events | [GDELT Project](https://gdeltproject.org/) (free, no key) | 100+ articles per refresh, geo-coded and clustered on the map |
| Live flights | [OpenSky Network](https://opensky-network.org/) (free, no key) | Real-time ADS-B transponder data for the visible map region |
| AI Intelligence Brief | Claude (Anthropic API) | 3-paragraph analyst summary auto-generated from current headlines |

**Key features**
- Dark ops-center UI with CartoDB dark basemap
- Marker clustering — red = high tension, orange = moderate, yellow = low concern
- Click any event or country to generate a region-focused AI brief
- Type any search term (e.g. `drone attack supply chain`) and press Enter to re-query
- Toggle flight overlay on/off
- Auto-refresh every 5 minutes
- Coordinate readout and countdown timer in footer

---

## Quick start

```bash
# 1. Clone
git clone https://github.com/YOUR_USERNAME/osint-ops.git
cd osint-ops

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set your Anthropic API key (get one at console.anthropic.com)
export ANTHROPIC_API_KEY=sk-ant-...

# 4. Run
uvicorn server:app --port 8080 --reload

# 5. Open
open http://localhost:8080
```

The app works without an API key — you just won't get AI briefs. Events and flights load from free public APIs.

---

## Tech stack

- **Backend**: Python · FastAPI · httpx · Anthropic SDK
- **Frontend**: Vanilla JS · Leaflet.js · LeafletMarkerCluster · CartoDB tiles
- **Data sources**: GDELT Project · OpenSky Network (both 100% free, no signup required)
- **AI**: Claude (claude-opus-4-8) for operational intelligence summaries

---

## Project structure

```
osint-ops/
├── server.py          # FastAPI backend — 3 routes: /api/events, /api/flights, /api/brief
├── requirements.txt
├── static/
│   └── index.html     # Full frontend — map, sidebar, controls (single file)
└── README.md
```

---

## API endpoints

| Endpoint | Description |
|---|---|
| `GET /api/events?query=conflict&timespan=6h` | Returns GDELT news articles with country metadata |
| `GET /api/flights?lat_min=20&lat_max=70&lon_min=-30&lon_max=60` | Returns live flight positions in bounding box |
| `GET /api/brief?query=conflict&region=Ukraine` | Returns AI-generated intelligence brief |

---

## Extending it

- **Add weather alerts** via [Open-Meteo](https://open-meteo.com/) (free)
- **Add ship tracking** via [AISHub](https://www.aishub.net/) or [MarineTraffic](https://www.marinetraffic.com/)
- **Export reports** as PDF — add a `/api/report` route that formats the brief + top events
- **Deploy to Railway / Render** — single `uvicorn` process, no database needed

---

## Data note

All data comes from public, open sources:
- GDELT indexes news from 100+ countries in 65 languages, updated every 15 minutes
- OpenSky Network is a crowd-sourced ADS-B receiver network — no military or private jets
- No personally identifiable information is collected or stored

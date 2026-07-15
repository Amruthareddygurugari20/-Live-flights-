import os
import re
import time
import asyncio
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional

import httpx
import anthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).parent

app = FastAPI(title="OSINT Ops Center")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

OPENSKY   = "https://opensky-network.org/api/states/all"
GNEWS_RSS = "https://news.google.com/rss/search"
CACHE_TTL = 300   # 5 minutes

_cache: dict = {}

# Country names → centroid [lat, lon]
CENTROIDS = {
    "ukraine":[49.0,32.0],"russia":[61.0,105.0],"israel":[31.5,34.8],
    "palestine":[31.9,35.2],"gaza":[31.4,34.3],"west bank":[31.9,35.2],
    "syria":[34.8,38.9],"iraq":[33.2,43.7],"iran":[32.4,53.7],
    "afghanistan":[33.9,67.7],"pakistan":[30.4,69.3],"india":[20.6,79.0],
    "china":[35.9,104.2],"taiwan":[23.7,121.0],"north korea":[40.3,127.5],
    "south korea":[35.9,127.8],"japan":[36.2,138.3],
    "united states":[37.1,-95.7],"usa":[37.1,-95.7],"america":[37.1,-95.7],
    "united kingdom":[55.4,-3.4],"britain":[55.4,-3.4],"uk":[55.4,-3.4],
    "france":[46.2,2.2],"germany":[51.2,10.5],"poland":[52.0,19.4],
    "turkey":[38.9,35.2],"saudi arabia":[23.9,45.1],"yemen":[15.6,48.5],
    "libya":[26.3,17.2],"sudan":[12.9,30.2],"ethiopia":[9.1,40.5],
    "somalia":[6.0,46.2],"niger":[17.6,8.1],"mali":[17.6,-4.0],
    "myanmar":[16.9,96.1],"venezuela":[6.4,-66.6],"colombia":[4.6,-74.1],
    "mexico":[23.6,-102.6],"brazil":[-14.2,-51.9],"nigeria":[9.1,8.7],
    "congo":[-4.0,21.8],"south africa":[-30.6,22.9],"australia":[-25.3,133.8],
    "canada":[56.1,-106.3],"indonesia":[-0.8,113.9],"philippines":[12.9,121.8],
    "egypt":[26.8,30.8],"morocco":[31.8,-7.1],"algeria":[28.0,1.7],
    "lebanon":[33.9,35.5],"jordan":[31.2,36.5],"armenia":[40.1,45.0],
    "azerbaijan":[40.4,47.9],"georgia":[42.3,43.4],"belarus":[53.7,28.0],
    "serbia":[44.0,21.0],"haiti":[19.0,-72.3],"myanmar":[16.9,96.1],
    "thailand":[15.9,101.0],"vietnam":[14.1,108.3],"cambodia":[12.6,104.9],
    "bangladesh":[23.7,90.4],"nepal":[28.4,84.1],"kenya":[0.0,37.9],
    "mozambique":[-18.7,35.5],"zimbabwe":[-20.0,30.0],"angola":[-11.2,17.9],
    "cameroon":[3.8,11.5],"chad":[15.5,18.7],"burkina faso":[12.4,-1.6],
    "senegal":[14.5,-14.5],"guinea":[11.0,-10.9],"tanzania":[-6.4,34.9],
    "kuwait":[29.3,47.5],"qatar":[25.4,51.2],"uae":[23.4,53.8],
    "bahrain":[26.0,50.6],"oman":[21.5,55.9],"peru":[-9.2,-75.0],
    "ecuador":[-1.8,-78.2],"chile":[-35.7,-71.5],"argentina":[-38.4,-63.6],
}


def detect_country(text: str):
    """Return (name, [lat, lon]) for the first country mentioned, or None."""
    lower = text.lower()
    # longer names first to avoid 'iran' matching before 'ukraine'
    for name, coords in sorted(CENTROIDS.items(), key=lambda x: -len(x[0])):
        if re.search(rf'\b{re.escape(name)}\b', lower):
            return name, coords
    return None


def jitter(lat, lon, spread=2.5):
    import random
    return lat + (random.random() - 0.5) * spread, lon + (random.random() - 0.5) * spread


async def fetch_gnews(query: str, num: int = 80) -> list[dict]:
    """Fetch Google News RSS and return list of article dicts."""
    cache_key = f"gnews:{query}:{num}"
    now = time.time()
    if cache_key in _cache:
        ts, data = _cache[cache_key]
        if now - ts < CACHE_TTL:
            return data

    params = {"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en", "num": num}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(GNEWS_RSS, params=params)
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as exc:
        return []

    articles = []
    for item in root.iter("item"):
        title  = (item.findtext("title") or "").strip()
        url    = (item.findtext("link") or "").strip()
        pub    = (item.findtext("pubDate") or "").strip()
        source = ""
        src_el = item.find("source")
        if src_el is not None:
            source = src_el.text or ""

        try:
            ts_str = parsedate_to_datetime(pub).strftime("%Y%m%dT%H%M%SZ") if pub else ""
        except Exception:
            ts_str = ""

        geo = detect_country(title)
        lat = lon = None
        country = ""
        if geo:
            country, coords = geo
            lat, lon = jitter(coords[0], coords[1])

        articles.append({
            "title":   title,
            "url":     url,
            "domain":  source,
            "sourcecountry": country.title() if country else "",
            "seendate": ts_str,
            "lat":     lat,
            "lon":     lon,
        })
        if len(articles) >= num:
            break

    _cache[cache_key] = (time.time(), articles)
    return articles


@app.get("/api/events")
async def get_events(query: str = "conflict military security attack", maxrecords: int = 80):
    articles = await fetch_gnews(query, maxrecords)
    return {"articles": articles}


@app.get("/api/flights")
async def get_flights(
    lat_min: float = 20.0, lat_max: float = 70.0,
    lon_min: float = -30.0, lon_max: float = 60.0,
):
    params = {"lamin": lat_min, "lomin": lon_min, "lamax": lat_max, "lomax": lon_max}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(OPENSKY, params=params)
            r.raise_for_status()
            data = r.json()
        flights = []
        for s in (data.get("states") or [])[:200]:
            if s[5] is not None and s[6] is not None:
                flights.append({
                    "icao": s[0], "callsign": (s[1] or "").strip(),
                    "country": s[2] or "", "lon": s[5], "lat": s[6],
                    "altitude": s[7] or 0, "velocity": s[9] or 0, "heading": s[10] or 0,
                })
        return {"flights": flights}
    except Exception as exc:
        return {"flights": [], "error": str(exc)}


@app.get("/api/brief")
async def get_brief(query: str = "conflict military security attack", region: Optional[str] = None):
    geo_query = f"{query} {region}" if region else query
    articles = await fetch_gnews(geo_query, 20)
    articles = articles[:15]

    if not articles:
        return {"brief": "No significant events in the current monitoring window.", "count": 0}

    headlines = "\n".join(
        f"- {a['title']} [{a['domain']} · {a['sourcecountry']}]"
        for a in articles if a["title"]
    )
    region_ctx = f" focused on {region}" if region else " globally"

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return {"brief": "Set ANTHROPIC_API_KEY to enable AI briefings.", "count": len(articles)}

    client_ai = anthropic.Anthropic(api_key=api_key)
    msg = client_ai.messages.create(
        model="claude-opus-4-8",
        max_tokens=500,
        messages=[{"role": "user", "content": (
            f"You are an intelligence analyst. Based on these recent headlines{region_ctx}, "
            f"write a concise 3-paragraph operational brief.\n\nHeadlines:\n{headlines}\n\n"
            "Cover: (1) key developments and hotspots, (2) patterns and trends, "
            "(3) areas to watch. Factual, analytical, under 200 words. "
            'Start with "INTEL BRIEF —".'
        )}],
    )
    return {"brief": msg.content[0].text, "count": len(articles)}


# Serve frontend — must be last
app.mount("/", StaticFiles(directory=str(HERE / "static"), html=True), name="static")

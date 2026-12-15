# Live Delivery Tracker: FastAPI + MongoDB Change Streams

Stream live location updates to a map using **FastAPI WebSockets**, **PyMongo**, **MongoDB Change Streams** and **native geospatial queries**, all from a single database.

The demo: seven trucks (🚚) leave a King's Cross depot and deliver advent gifts across London, and you watch them move in real time on a dark, MongoDB-styled map.

- **Change Streams** tell the app when a delivery changes.
- **WebSockets** push each change to the browser. Each browser gets its own change stream, and **MongoDB filters it to the map area** you're viewing (`$geoWithin`).
- **A `2dsphere` index with `$near` and `$geoNear`** find deliveries near any point and measure how far each truck still has to go.

Prefer to build it step by step? Follow the [tutorial](tutorial1.md).

## Run it end to end

### 1. Prerequisites

- Python 3.11+
- A MongoDB **replica set**. Change Streams need one, and a free [MongoDB Atlas](https://www.mongodb.com/cloud/atlas/register) cluster is one by default.

### 2. Install

```bash
git clone https://github.com/<your-username>/fastapi-location-tracker.git
cd fastapi-location-tracker
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure `.env`

Copy the example file, then edit `.env` with your own values:

```bash
cp .env.example .env
```

```env
MONGODB_URI=mongodb+srv://<user>:<password>@<cluster>.mongodb.net/
MONGODB_DATABASE=fleet_tracking
```

- Get the URI from Atlas: **Connect → Drivers → Python**, then replace `<password>`.
- In Atlas, add your IP under **Network Access**.
- `MONGODB_DATABASE` is optional. `.env` is git-ignored, so keep it out of commits.

### 4. Load sample data

```bash
python seed.py --reset
```

Creates 7 deliveries at the King's Cross depot and the indexes.

### 5. Start the server

```bash
uvicorn main:app --reload
```

Look for `MongoDB connected successfully`.

### 6. Open the map

Go to **<http://127.0.0.1:8000/ui/>**. The top-right badge should say **Live**.

### 7. Start the trucks

In a second terminal (venv active):

```bash
python seed.py --simulate
```

Trucks leave the depot one by one and drive to their customers, leaving a dashed track, with a live feed, progress bars and ETAs. Each pin gets a ✓ when its gift is delivered. Re-run `python seed.py --reset --simulate` to watch again, or use `python seed.py --loop` to keep it running (Ctrl+C to stop).

### 8. Try the geo features

- Pan or zoom the map away from the trucks. MongoDB only sends updates for the area on screen; pan back and they resume.
- Set a radius and click **Search around map center** to run the `$near` query. The map draws the circle and fades trucks outside it; **Clear** removes it.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/deliveries/nearby?longitude=&latitude=&radius=` | Deliveries within `radius` metres |
| `POST` | `/deliveries/{id}/location` | Move a truck: `{"longitude": .., "latitude": ..}` |
| `POST` | `/deliveries/{id}/deliver` | Mark a gift delivered |
| `WS` | `/ws/locations` | Live updates. Send `{"bounds": [west, south, east, north]}` to pick an area |

Interactive docs: <http://127.0.0.1:8000/docs>

## Project layout

| File | Role |
| --- | --- |
| [main.py](main.py) | App setup with the MongoDB connection (async lifespan), endpoints, and WebSocket |
| [change_stream.py](change_stream.py) | One change stream per browser, filtered to its map area by MongoDB |
| [database.py](database.py) | Collection name, index setup and the `$geoNear` distance helper |
| [models.py](models.py) | Request model and message shape |
| [seed.py](seed.py) | Sample data and truck simulator |
| [static/index.html](static/index.html) | Map UI |

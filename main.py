import os
import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager

import matplotlib
matplotlib.use("Agg")                      # no GUI backend
import matplotlib.style
from matplotlib.figure import Figure       # avoid pyplot global state
import numpy as np
import mysql.connector

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from lib.settings import ReadConfig

config = ReadConfig()

IMAGE_PATH = os.path.abspath("static/powerchart.png")
REFRESH_SECONDS = 15          # how often the chart is rebuilt
WINDOW_MINUTES = 70
MAX_POINTS = 600              # downsample cap per outlet

DB_CONFIG = dict(
    host="localhost",
    user="sony",
    password="Sony123456",
    database="PowerConsumption",
)


def fetch_data(minutes):
    """One connection, returns (series_by_outlet, time_labels, latest_energy_by_outlet)."""
    series = defaultdict(list)
    labels = []
    energy = {}
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT event_time, power, outlet_no FROM Power "
            "WHERE event_time > NOW() - INTERVAL %s MINUTE ORDER BY event_time DESC",
            (minutes,),
        )
        for event_time, power, outlet_no in cur:
            o = int(outlet_no)
            series[o].append(float(power))
            if o == 0:
                labels.append(event_time.strftime("%H:%M:%S"))

        for i in range(config.no_outlets):
            cur.execute(
                "SELECT energy FROM Power WHERE outlet_no = %s "
                "ORDER BY event_time DESC LIMIT 1", (i,)
            )
            row = cur.fetchone()
            energy[i] = float(row[0]) if row else 0.0
        cur.close()
    finally:
        conn.close()
    return series, labels, energy


def build_chart():
    series, labels, energy = fetch_data(WINDOW_MINUTES)

    if len(labels) < 25 or not series.get(0) or not series.get(1):
        print("DEBUG: Not enough data points to plot. Skipping chart creation.")
        return

    # Downsample so we never plot more than MAX_POINTS
    step = max(1, len(labels) // MAX_POINTS)
    labels = labels[::step]

    colors = {0: "red", 1: "yellow", 2: "white", 3: "purple",
              4: "blue", 5: "pink", 6: "grey", 7: "green"}

    with matplotlib.style.context("dark_background"):
        fig = Figure(figsize=(12, 5))
        ax = fig.subplots()

        for o, vals in sorted(series.items()):
            y = np.asarray(vals[::step])
            ax.plot(np.arange(len(y)), y, color=colors.get(o, "cyan"), linewidth=2)

        main = np.concatenate([np.asarray(series[0]), np.asarray(series[1])])
        ax.set_xlim(-1, len(labels))
        ax.set_ylim(main.min() - 10, main.max() + 10)
        ax.axhline(main.mean(), color="gray", linestyle="--", linewidth=1)

        tick_step = max(1, len(labels) // 5)
        ticks = np.arange(0, len(labels), tick_step)
        ax.set_xticks(ticks)
        ax.set_xticklabels([labels[t] for t in ticks])

        ax.invert_xaxis()      # newest value on the right (data is ordered DESC)
        ax.set_title("Power Consumption (W)")
        ax.set_xlabel("Time")
        ax.set_ylabel("Power (W)")

        for i in range(config.no_outlets):
            ax.text(
                0.02 + i * 0.125, -0.2, f"Display{i}\n{energy.get(i, 0):.2f}kWh",
                transform=ax.transAxes, fontsize=10, verticalalignment="center",
                color="white",
                bbox=dict(facecolor=colors.get(i, "cyan"), edgecolor="none", alpha=0.8,
                          pad=5.0, boxstyle="round,pad=0.5"),
            )

        # Write to a temp file, then swap atomically (no half-written image)
        tmp = IMAGE_PATH + ".tmp"
        fig.savefig(tmp, dpi=200, bbox_inches="tight", format="png")
        os.replace(tmp, IMAGE_PATH)
    # fig is not registered with pyplot, so it is freed when it goes out of scope


async def refresher():
    while True:
        try:
            await asyncio.to_thread(build_chart)   # keep the event loop free
        except Exception as e:
            print(f"DEBUG: Error creating chart: {e}")
        await asyncio.sleep(REFRESH_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(refresher())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="template")


def cache_bust(static_path) -> str:
    static_path_str = str(static_path)
    local_path = os.path.join(os.path.abspath("."), static_path_str.lstrip("/"))
    if os.path.exists(local_path):
        return f"{static_path_str}?v={int(os.path.getmtime(local_path))}"
    return static_path_str

templates.env.filters["cache_bust"] = cache_bust


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.get("/api/image-version")
async def get_image_version():
    # Cheap: just report the mtime of the already-rendered image
    if os.path.exists(IMAGE_PATH):
        return JSONResponse({"version": int(os.path.getmtime(IMAGE_PATH))})
    return JSONResponse({"version": 0})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8080)   # no reload in production
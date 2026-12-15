import os
import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager

import matplotlib
matplotlib.use("Agg")                      # no GUI backend
import matplotlib.style
from matplotlib.offsetbox import TextArea, HPacker, VPacker, AnnotationBbox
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
REFRESH_SECONDS = 2          # how often the chart is rebuilt
WINDOW_MINUTES = 70
MAX_POINTS = 400              # downsample cap per outlet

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
            energy[i] = float(row[0]) / 1000 if row else 0.0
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

    colors = {0: "#1428A0", 1: "#26734D", 2: "#A50034", 3: "#00759B",
              4: "#FFFFFF", 5: "pink", 6: "grey", 7: "green"}
    displays = {0: "----\nQM55C", 1: "SONY\n55BZ35P", 2: "LG\nUH5", 3: "---\n55BZ40P",
                4: "SONY\n55BZ40L", 5: "Samsung\nQM55C", 6: "Display6", 7: "Display7"}

    with matplotlib.style.context("dark_background"):
        fig = Figure(figsize=(12, 5))
        ax = fig.subplots()

        for o, vals in sorted(series.items()):
            y = np.asarray(vals[::step])
            ax.plot(np.arange(len(y)), y, color=colors.get(o, "cyan"), linewidth=2)
            print(f"DEBUG: Outlet {o}: {vals[-1]}")

        parts = []
        for i in range(config.no_outlets):
            parts.append(np.asarray(series[i][::step]))
        main = np.concatenate(parts)
#        main = np.concatenate([np.asarray(series[0]), np.asarray(series[1])])
        ax.set_xlim(-1, len(labels))
        ax.set_ylim(main.min() - 10, main.max() + 10)
#        ax.axhline(main.mean(), color="gray", linestyle="--", linewidth=1)
        print(f"DEBUG: Mean power: {main.mean():.2f} W, Min: {main.min():.2f} W, Max: {main.max():.2f} W")

        tick_step = max(1, len(labels) // 5)
        ticks = np.arange(0, len(labels), tick_step)
        ax.set_xticks(ticks)
        ax.set_xticklabels([labels[t] for t in ticks])

        ax.invert_xaxis()      # newest value on the right (data is ordered DESC)
        ax.set_title("Power Consumption (W)")
        ax.set_xlabel("Time")
        ax.set_ylabel("Power (W)")
        ax.yaxis.set_label_position("right")
        ax.yaxis.tick_right()


        for i in range(config.no_outlets):
            value = f"{energy.get(i, 0):.2f}"
            whole, frac = value.split(".")
            print(f"DEBUG: Outlet {i}: Energy = {whole}.{frac} kWh")

            kw = dict(color="white")
            name_t  = TextArea(
                displays.get(i, f"Display{i}"), 
                textprops=dict(fontsize=10, multialignment="center", **kw)
                )
            whole_t = TextArea(whole,       textprops=dict(fontsize=10, fontweight="bold", **kw))
            frac_t  = TextArea(f".{frac}",  textprops=dict(fontsize=7,  fontweight="bold", **kw))
            unit_t  = TextArea(" kWh",      textprops=dict(fontsize=10, fontweight="bold", **kw))

            row = HPacker(children=[whole_t, frac_t, unit_t], align="baseline", pad=0, sep=0)
            box = VPacker(children=[name_t, row], align="center", pad=0, sep=3)

            ab = AnnotationBbox(
                box, (0.06 + i * 0.125, -0.2),
                xycoords="axes fraction",
                box_alignment=(0.5, 0.5),
                frameon=True,
                pad=0.5,
                bboxprops=dict(
                    boxstyle="round,pad=0.3",
                    facecolor=colors.get(i, "cyan"),
                    edgecolor="none",
                    alpha=0.8,
                ),
            )
            ax.add_artist(ab)
            if i > 0:
                whole_d = TextArea("+50",       textprops=dict(fontsize=10, fontweight="bold", **kw))
                unit_d = TextArea("%",       textprops=dict(fontsize=10, fontweight="bold", **kw))
                row = HPacker(children=[whole_d, unit_d], align="baseline", pad=0, sep=0)
                box = VPacker(children=[row], align="center", pad=0, sep=3)
                pb = AnnotationBbox(
                    box, (0.06 + i * 0.125, -0.33),
                    xycoords="axes fraction",
                    box_alignment=(0.5, 0.5),
                    frameon=False,
                    pad=0.5,
                    bboxprops=dict(
                        boxstyle="round,pad=0.3",
                        facecolor="none",
                        edgecolor="none",
                        alpha=0.8,
                    ),
                )
                ax.add_artist(pb)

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

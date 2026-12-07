import os
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import matplotlib.pyplot as plt
import numpy as np
import mysql.connector

from lib.settings import ReadConfig

config = ReadConfig()

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="template")

# Path to your image on disk
IMAGE_PATH = os.path.abspath("static/powerchart.png")

def get_data(no_minutes=120):
    np_data = np.empty((0, 3))
    try:
        # 1. Establish the connection
        conn = mysql.connector.connect(
            host="localhost",
            user="sony",
            password="Sony123456",
            database="PowerConsumption"
        )
        cursor = conn.cursor()

        # 2. Execute a parameterized query (prevents SQL injection)
        query = "SELECT event_time, power, outlet_no FROM Power where event_time > NOW() - INTERVAL %s MINUTE ORDER BY event_time DESC"
        cursor.execute(query, (no_minutes,))

        # 3. Fetch and display the results
        for row in cursor.fetchall():
            event_time = row[0].strftime('%H:%M:%S') 
            np_data = np.append(np_data, [[event_time, row[2], float(row[1])]], axis=0)

    except mysql.connector.Error as err:
        print(f"Database error: {err}")

    finally:
        # 4. Clean up resources
        if 'cursor' in locals(): cursor.close()
        if 'conn' in locals(): conn.close()
        return np_data

def get_energy_data(outlet_no=1):
    np_data = np.empty((0, 3))
    try:
        # 1. Establish the connection
        conn = mysql.connector.connect(
            host="localhost",
            user="sony",
            password="Sony123456",
            database="PowerConsumption"
        )
        cursor = conn.cursor()

        # 2. Execute a parameterized query (prevents SQL injection)
        query = "SELECT energy FROM Power where outlet_no = %s order by event_time DESC limit 0,1"
        cursor.execute(query, (outlet_no,))

        # 3. Fetch and display the results
        for row in cursor.fetchall():
            #np_data = np.append(np_data, [[row[0]]], axis=0)
            energy = row[0]

    except mysql.connector.Error as err:
        print(f"Database error: {err}")

    finally:
        # 4. Clean up resources
        if 'cursor' in locals(): cursor.close()
        if 'conn' in locals(): conn.close()
        return energy

def create_double_line_chart(data):
    plt.style.use('dark_background')

    # plot
    fig, ax = plt.subplots(figsize=(12, 5), dpi=300)

    ax.invert_xaxis()

    ## Prepp arrays
    x_data = []
    np_data_0 = np.empty((0, 1))
    np_data_1 = np.empty((0, 1))
    np_data_2 = np.empty((0, 1))
    np_data_3 = np.empty((0, 1))
    np_data_4 = np.empty((0, 1))
    np_data_5 = np.empty((0, 1))
    np_data_6 = np.empty((0, 1))
    np_data_7 = np.empty((0, 1))

    ## Excract data and append to arrays
    for i in range(data.shape[0]):
        if data[i,1] == '0':
            np_data_0 = np.append(np_data_0, [[float(data[i,2])]], axis=0)
            x_data.append(data[i,0])
        elif data[i,1] == '1':
            np_data_1 = np.append(np_data_1, [[float(data[i,2])]], axis=0)
        elif data[i,1] == '2':
            np_data_2 = np.append(np_data_2, [[float(data[i,2])]], axis=0)
        elif data[i,1] == '3':
            np_data_3 = np.append(np_data_3, [[float(data[i,2])]], axis=0)
        elif data[i,1] == '4':
            np_data_4 = np.append(np_data_4, [[float(data[i,2])]], axis=0)
        elif data[i,1] == '5':
            np_data_5 = np.append(np_data_5, [[float(data[i,2])]], axis=0)
        elif data[i,1] == '6':
            np_data_6 = np.append(np_data_6, [[float(data[i,2])]], axis=0)
        elif data[i,1] == '7':
            np_data_7 = np.append(np_data_7, [[float(data[i,2])]], axis=0)

    ## Make sure we have enough data points to plot
    if len(x_data) < 25 or np_data_0.size == 0 or np_data_1.size == 0:
        print("DEBUG: Not enough data points to plot. Skipping chart creation.")
        return  

    ## Plot data
    # bzl_plot, = ax.plot(x_data, np_data_0[:,0], color='red', linewidth=2, label='55BZ40L')
    # bzp_plot, = ax.plot(x_data, np_data_1[:,0], color='yellow', linewidth=2, label='55BZ40P')
    plot0, = ax.plot(x_data, np_data_0[:,0], color='red', linewidth=2)
    plot1, = ax.plot(x_data, np_data_1[:,0], color='yellow', linewidth=2)
    plot2, = ax.plot(x_data, np_data_2[:,0], color='white', linewidth=2)
    plot3, = ax.plot(x_data, np_data_3[:,0], color='purple', linewidth=2)
    plot4, = ax.plot(x_data, np_data_4[:,0], color='blue', linewidth=2)
    plot5, = ax.plot(x_data, np_data_5[:,0], color='pink', linewidth=2)
    plot6, = ax.plot(x_data, np_data_6[:,0], color='grey', linewidth=2)
    plot7, = ax.plot(x_data, np_data_7[:,0], color='green', linewidth=2)

    #ax.legend(handles=[bzl_plot, bzp_plot], loc='upper left', bbox_to_anchor=(0.02, 0.98), frameon=True, facecolor='#1c1c1c', edgecolor='gray', framealpha=1.0)
    
    ## Set axis limits and ticks
    ax.set(xlim=(-1, len(x_data)), xticks=np.arange(0, len(x_data), len(x_data)//5),
        ylim=(min(np_data_0[:,0].min(), np_data_1[:,0].min())-10, max(np_data_0[:,0].max(), np_data_1[:,0].max())+10),
        yticks=np.arange(min(np_data_0[:,0].min(), np_data_1[:,0].min()), max(np_data_0[:,0].max(), np_data_1[:,0].max()), 20))
    ax.axhline(np.mean(np.concatenate([np_data_0[:,0], np_data_1[:,0]])), color='gray', linestyle='--', linewidth=1)

    # these are matplotlib.patch.Patch properties
    props = dict(boxstyle='round', facecolor='wheat', alpha=0.5)


    for i in range(0,config.no_outlets):
        energy_data = float(get_energy_data(outlet_no=i))
        title_text = f'Dispplay{i}\n{energy_data:.2f}kWh'
        x_pos = 0.02 + (i * 0.125)  # Adjust the multiplier to control spacing

        # place a text box in under graph in axes coords
        ax.text(x_pos, -0.2, f'{title_text}', 
                transform=ax.transAxes, 
                fontsize=10,
                verticalalignment='center',
                color='blue',
                bbox=dict(
                    facecolor="yellow",   # Background fill color
                    edgecolor="none",    # Border color (use "none" for no border)
                    alpha=0.8,            # Background transparency (0 to 1)
                    pad=5.0,              # Padding inside the box in points
                    boxstyle="round,pad=0.5"  # Optional: rounded corners
                    ),
                )

    ## Reverse X axis to make sure latest value is on the right side of the chart
    ax.set_xinverted(True)
    

    ax.set_title("Power Consumption (W)")
    ax.set_xlabel("Time")
    ax.set_ylabel("Power (W)")

    #plt.show()
    plt.savefig(f'static/powerchart.png', dpi=200, bbox_inches='tight')
    print(f"DEBUG: Chart saved to static/powerchart.png")
    plt.close(fig)  # Close the figure to free up memory


def cache_bust(static_path) -> str:
    # FIX: Convert the Starlette URL object to a plain string first
    static_path_str = str(static_path)
    
    base_dir = os.path.abspath(".") 
    local_path = os.path.join(base_dir, static_path_str.lstrip("/"))
    
    if os.path.exists(local_path):
        mtime = int(os.path.getmtime(local_path))
        return f"{static_path_str}?v={mtime}"
    
    print(f"DEBUG: File not found at {local_path}") 
    return static_path_str

templates.env.filters["cache_bust"] = cache_bust

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")

# NEW: Endpoint for JavaScript to poll
@app.get("/api/image-version")
async def get_image_version():
    ## Create chart    
    try:
        data = get_data(no_minutes=70)
        create_double_line_chart(data)
    except Exception as e:
        print(f"DEBUG: Error creating chart: {e}")

    if os.path.exists(IMAGE_PATH):
        mtime = int(os.path.getmtime(IMAGE_PATH))
        return JSONResponse({"version": mtime})
    return JSONResponse({"version": 0})



if(__name__) == '__main__':
        import uvicorn
        uvicorn.run(
        "main:app",
        host    = "0.0.0.0",
        port    = 8080,
        reload  = True
    )


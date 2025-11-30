import fastf1
import arcade
import arcade.gui
import numpy as np
from scipy.interpolate import interp1d
import time

WIDTH = 1050
HEIGHT = 700

YEAR = 2024
LOC = "Bahrain"
TYPE = "R" # Not working for Quali rn - needs fix
# Get race data and telemetry
fastf1.Cache.enable_cache("cache")
session = fastf1.get_session(YEAR, LOC, TYPE)
session.load(weather=False)

drivers = session.drivers
laps = {d: session.laps.pick_drivers(d) for d in drivers}

telemetry = {}
for d in drivers: 
    car_data = laps[d].get_telemetry()
    telemetry[d] = car_data[['X', 'Y', 'Time', 'Distance']].dropna()

driver_team = {}
for d in drivers:
    first_lap = session.laps.pick_drivers(d).iloc[0]
    driver_team[d] = first_lap["Team"]

TEAM_COLORS = {
    "Red Bull Racing": arcade.color.DARK_BLUE,
    "Ferrari": arcade.color.RED,
    "McLaren": arcade.color.ORANGE,
    "Mercedes": arcade.color.TEAL,
    "Aston Martin": arcade.color.BRITISH_RACING_GREEN,
    "Alpine": arcade.color.BLUE,
    "Williams": arcade.color.ROYAL_BLUE,
    "RB": arcade.color.CYAN,
    "Kick Sauber": arcade.color.LIME_GREEN,
    "Haas F1 Team": arcade.color.GRAY,
}

total_laps = session.results.iloc[0]["Laps"]

print("TELEMETRY EXTRACTED")


# Synchronize the time so the cars move correctly using a predefined number of equal time intervals (5000)
t_global = np.linspace(
    min(t['Time'].dt.total_seconds().min() for t in telemetry.values()),
    max(t['Time'].dt.total_seconds().max() for t in telemetry.values()),
    10000 
)

interp_positions = {}

for d, t in telemetry.items():
    ts = t['Time'].dt.total_seconds()
    fx = interp1d(ts, t['X'], bounds_error=False, fill_value="extrapolate")
    fy = interp1d(ts, t['Y'], bounds_error=False, fill_value="extrapolate")
    interp_positions[d] = np.column_stack([fx(t_global), fy(t_global)])

print("TIME ALIGNMENT COMPLETE")


# Normalizing coordinates (originally relative to track - arcade uses bottom left)
all_x = np.concatenate([t['X'].values for t in telemetry.values()])
all_y = np.concatenate([t['Y'].values for t in telemetry.values()])

min_x, max_x = all_x.min(), all_x.max()
min_y, max_y = all_y.min(), all_y.max()

def normalize(pos, width=WIDTH, height=HEIGHT, padx = 100, pady = 50):
    x, y = pos[:,0], pos[:,1]
    nx = (x - min_x) / (max_x - min_x)
    ny = (y - min_y) / (max_y - min_y)

    px = 10 + nx*(width - 2*padx-15)
    py = pady + ny*(height - 2*pady)

    return np.column_stack([px, py])


screen_pos = {}
for d, pos in interp_positions.items():
    screen_pos[d] = normalize(pos)

print("COORDINATES NORMALIZED")

driver = list(interp_positions.keys())[0]
driver_data = laps[driver].get_telemetry()[['X','Y']].dropna().values
track_line = normalize(driver_data)
track_points = [(x, y) for x, y in track_line]


# Frame indexing for speed issues
FPS = 60
SIM_SPEED = 3
FRAME_STEP = 1

frame_indices = np.arange(0, len(t_global), FRAME_STEP, dtype=np.int32)



# Temporary rendering engine with Arcade - will optimize later really slow right now

cars = arcade.SpriteList()
for d in drivers:
    team = driver_team[d]
    color = TEAM_COLORS.get(team, arcade.color.BLACK)

    car = arcade.SpriteCircle(3, color)
    cars.append(car)

driver_distance = {d: telemetry[d]['Distance'].values for d in drivers}
driver_lap = {d: laps[d]['LapStartTime'].values for d in drivers}
driver_names = {d: session.get_driver(d)['FullName'] for d in drivers}
#print(driver_lap)

def calc_lap(current_time, driver_laps):

    lap_start_seconds = [(driver_laps[i] - driver_laps[0])/1000000000 for i in range(len(driver_laps))]
    #print(lap_start_seconds)
    for i in range(len(lap_start_seconds)):
        if int(lap_start_seconds[i]) >= current_time:
            return i

class RaceWindow(arcade.Window):
    def __init__(self):
        super().__init__(WIDTH, HEIGHT, f"Replay of {LOC} {YEAR}")
        self.background_color = arcade.color.GRAY_BLUE
        self.cars = cars
        self.frame = 0
        self.max_frame = len(frame_indices)-1
        self.leaderboard = []
        self.current_lap = 0
        

        self.timer_text = arcade.Text(
            "",
            15, HEIGHT - 30, 
            arcade.color.WHITE,
            14
        )

        self.completion_text = arcade.Text(
            "",
            200, HEIGHT - 30,
            arcade.color.WHITE,
            14
        )

        self.pausex = 915
        self.pausey = 200
        self.pausewidth = 60
        self.pauseheight = 30

        self.cont = True
    
    def update_leaderboard(self):
        frame_idx = frame_indices[self.frame]
        current_time = t_global[frame_idx]
        ranking = []
        for d in drivers:
            lap = calc_lap(current_time, driver_lap[d])
            distance = driver_distance[d][min(frame_idx, len(driver_distance[d])-1)]
            ranking.append((d, lap, distance))

        ranking.sort(key=lambda x: (x[1], x[2]), reverse=True)
        self.leaderboard = ranking
        leader = self.leaderboard[0]
        self.current_lap = leader[1]

    def on_draw(self):
        self.clear()
        arcade.draw_lines(track_points, arcade.color.WHITE, 8)

        idx = frame_indices[self.frame]

        for i, pos in enumerate(screen_pos.values()):
            self.cars[i].center_x = pos[idx, 0]
            self.cars[i].center_y = pos[idx, 1]

        self.cars.draw()

        self.timer_text.draw()

        self.completion_text.draw()

        y = HEIGHT - 50
        for rank, (driver, lap, dist) in enumerate(self.leaderboard[:20], start=1):
            name = driver_names.get(driver, driver)
            text = f"{rank}. {name} - {driver}"

            arcade.draw_text(text, 860, y, arcade.color.WHITE, 14)
            y-=20
        
        arcade.draw_lbwh_rectangle_filled(
            self.pausex, self.pausey, self.pausewidth, self.pauseheight,
            arcade.color.BLUE
        )
        
        arcade.draw_text(
            "Pause",
            self.pausex+5, self.pausey+7,
            arcade.color.WHITE,
            16
        )
    
    def on_mouse_press(self, x, y, button, modifiers):
        if (self.pausex <= x and self.pausex + self.pausewidth >= x and 
            self.pausey <= y and self.pausey + self.pauseheight >= y):

            self.cont = not (self.cont)
        

    def on_update(self, delta_time):
        if self.cont:
            self.frame += 1
        if self.frame >= self.max_frame:
            self.frame = self.max_frame

        self.timer_text.text = f"Frame {self.frame}/{self.max_frame}"
        completed = int(100*self.frame/(self.max_frame+1))
        self.completion_text.text = f"Lap {self.current_lap} / {int(total_laps)}"
        if self.frame % 10 == 0:
            self.update_leaderboard()
        time.sleep(1/120)


# Running program

window = RaceWindow()
arcade.run()
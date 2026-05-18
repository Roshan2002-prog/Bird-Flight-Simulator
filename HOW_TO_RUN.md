# How to Run — Coordinate-Driven Robot Control

This document explains how to set up and run the robot from scratch,
from powering on the hub to receiving real coordinates from the VR and SIGNAL team.

---

## What this project does

The Mould King MKH4.0 hub is connected to your laptop over Bluetooth.
Your laptop runs a Python script that receives coordinates over WebSocket
and drives the robot motors in real time based on those coordinates.

```
VR / SIGNAL Team
      |
      |  sends coordinates over WebSocket
      v
coordinate_driver.py  (runs on your laptop)
      |
      |  sends motor commands over Bluetooth
      v
Mould King MKH4.0 Hub  →  Physical Robot
```

Motor A controls forward and backward.
Motor B controls left and right steering.
The robot drives and steers at the same time — it cannot spin in place.

---

## Files in this project

| File | What it does |
|---|---|
| `coordinate_driver.py` | Main script — runs the WebSocket server and drives the hub |
| `test_ws_sender.py` | Test script — sends fake coordinates to simulate the VR team |
| `controller.py` | Handles all Bluetooth communication with the hub |
| `config.json` | Settings — device name, speeds, thresholds |
| `test_run.py` | Old static sequence script — still works independently |
| `requirements.txt` | Python packages needed |

---

## Before you start — one time setup

### 1. Make sure Python and Bluetooth are ready

- Python 3.9 or later must be installed
- Bluetooth must be turned on on your laptop

### 2. Open a terminal and go to the project folder

```bash
cd Desktop/Gamification
```

### 3. Create and activate the virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

You only need to do steps 3 and 4 once.

---

## Every time you run

### Step 1 — Power on the Mould King hub

- Turn the hub on
- Make sure the official Mould King mobile app is fully closed
- Make sure Bluetooth is on on your laptop

### Step 2 — Open Terminal 1 and activate the environment

```bash
cd Desktop/Gamification
source .venv/bin/activate
```

### Step 3 — Start the main driver

```bash
python3 coordinate_driver.py
```

Wait until you see all three of these lines:

```
[WS] Listening on ws://0.0.0.0:8765
[BLE] Scanning for hub — make sure it is powered on...
[BLE] Hub ready — running coordinate control loop at 10 Hz
```

Do not close this terminal. It must stay running the entire time.
This terminal is the connection between the WebSocket server and the robot.

### Step 4 — Open a second terminal

Open a new terminal window. Do not close Terminal 1.

```bash
cd Desktop/Gamification
source .venv/bin/activate
```

### Step 5 — Run the test scenarios

```bash
python3 test_ws_sender.py
```

This sends fake coordinates that simulate the VR team.
The robot will move through 5 scenarios automatically.

---

## The 5 test scenarios

| Scenario | What happens |
|---|---|
| 1. Straight forward | Robot drives 2 metres straight ahead |
| 2. Turn left | Target is to the left — robot steers left and drives to it |
| 3. Turn right | Target is to the right — robot steers right and drives to it |
| 4. U-turn | Target is directly behind — robot reverses and steers around |
| 5. Square path | Robot visits 4 waypoints in a square and returns to start |

Each scenario runs automatically one after the other.
The second terminal shows the robot's simulated position, heading, and distance to target every 100ms.

---

## Reading the terminal output

Terminal 1 shows the live state received from the sender:

```
[WS] State → {'robot_x': 0.07, 'robot_y': 0.0, 'robot_heading': 0.0, 'target_x': 2.0, 'target_y': 0.0}
```

Terminal 2 shows what action the robot is taking each tick:

```
t= 0.3s  FWD+STEER-L   pos=( 0.21,  0.00)  hdg=  18.0°  dist=1.79m
```

| Column | Meaning |
|---|---|
| `t=` | Time since this scenario started |
| Action | What the motors are doing right now |
| `pos=` | Robot's current position in metres |
| `hdg=` | Robot's current heading in degrees |
| `dist=` | Distance remaining to the target |

Actions you will see:

| Action | Meaning |
|---|---|
| `STRAIGHT` | Driving forward, no steering needed |
| `FWD+STEER-L` | Driving forward and steering left |
| `FWD+STEER-R` | Driving forward and steering right |
| `REV+STEER-L` | Reversing and steering left |
| `REV+STEER-R` | Reversing and steering right |

---

## Connecting the real VR and SIGNAL team

When the VR and SIGNAL team are ready, you do not change any code.

Keep Terminal 1 running `coordinate_driver.py` exactly as above.
The VR and SIGNAL team connect their system to:

```
ws://<your-laptop-ip>:8765
```

To find your laptop IP address:

```bash
ipconfig getifaddr en0
```

They must stream JSON messages in this format continuously:

```json
{
  "robot_x": 1.2,
  "robot_y": 0.5,
  "robot_heading": 34.0,
  "target_x": 3.0,
  "target_y": 2.0
}
```

| Field | Required | Description |
|---|---|---|
| `robot_x` | Yes | Robot's current X position in metres (from VR tracking) |
| `robot_y` | Yes | Robot's current Y position in metres (from VR tracking) |
| `robot_heading` | Optional | Direction the robot faces in degrees. 0 = East, 90 = North |
| `target_x` | Yes | X position the robot should drive to |
| `target_y` | Yes | Y position the robot should drive to |

The robot will move and correct itself every 100ms based on the incoming coordinates.
It stops automatically when it arrives within 15cm of the target.

Partial updates are allowed. The VR team can send robot position updates separately
from the SIGNAL team sending target updates. The driver merges them automatically.

---

## Coordinate system — bird's eye view

```
        +Y (North)
         |
         |
-X ------+------ +X (East)
         |
         |
        -Y (South)

Heading: 0° = East, 90° = North, 180° = West, -90° = South
```

---

## Adjusting settings in config.json

| Setting | Default | What it does |
|---|---|---|
| `device_name` | `YX-01EB2C` | BLE name of your hub |
| `ws_port` | `8765` | Port the WebSocket server listens on |
| `drive_speed` | `12288` | Motor A speed (0 to 32767) |
| `turn_speed` | `12288` | Motor B speed (0 to 32767) |
| `steer_dead_zone_deg` | `10` | Heading error below this = drive straight, no steering |
| `arrive_threshold_m` | `0.15` | How close to the target before stopping (metres) |
| `coord_scale` | `1.0` | Scale factor if VR units do not match physical metres |

If the robot moves too fast, lower `drive_speed`.
If it overshoots turns, lower `turn_speed` or raise `steer_dead_zone_deg`.
If VR coordinates are in a different unit scale, adjust `coord_scale`.

---

## Stopping the robot

Press `Ctrl + C` in Terminal 1 at any time.
The robot will stop all motors and disconnect from the hub cleanly.

---

## Troubleshooting

**Hub not found**
- Make sure the hub is powered on before running `coordinate_driver.py`
- Close the Mould King mobile app completely
- Check that `device_name` in `config.json` matches the hub's BLE name exactly

**Connection refused when running test_ws_sender.py**
- `coordinate_driver.py` must be running in Terminal 1 first
- Check that both terminals are in the same folder with the venv activated

**Robot does not move**
- Wait for `[BLE] Hub ready` in Terminal 1 before running the sender
- Check that the hub battery is charged
- Make sure the motor cables are plugged into the correct ports

**Robot moves the wrong direction**
- Swap `CW` and `CCW` for Motor A or B in the relevant section of the code
- Or physically swap which port the motor is plugged into on the hub

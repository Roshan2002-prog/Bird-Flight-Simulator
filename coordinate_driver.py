"""
coordinate_driver.py
Drives the MKH4.0 hub from real-time VR/SIGNAL coordinates over WebSocket.

Expected WebSocket message (JSON) from VR/SIGNAL team:
  {
    "robot_x":      <float>,   # robot's current X in metres (bird's-eye view)
    "robot_y":      <float>,   # robot's current Y in metres
    "robot_heading": <float>,  # optional: degrees from East, CCW positive
    "target_x":     <float>,   # destination X
    "target_y":     <float>    # destination Y
  }

You can also stream partial updates — only the fields you include are merged
into the running state, so the VR team can send robot position separately
from target position if needed.

Coordinate convention (bird's-eye view):
  +X = East  (right on map)
  +Y = North (up on map)
  heading 0° = East, 90° = North  (standard math convention)

Motor wiring assumed:
  Motor A — drive  (CCW = forward, CW = backward)
  Motor B — steer  (CCW = turn left, CW = turn right)
"""

import asyncio
import json
import math

import websockets

from controller import MKH4Controller, MotorCmd


# ---------------------------------------------------------------------------
# Navigation helpers
# ---------------------------------------------------------------------------

def _angle_diff(target_deg: float, current_deg: float) -> float:
    """Signed heading error in [-180, 180]. Positive means turn left (CCW)."""
    d = (target_deg - current_deg) % 360.0
    return d - 360.0 if d > 180.0 else d


def coords_to_motors(state: dict, cfg: dict) -> tuple:
    """
    Returns (cmd_A, cmd_B) MotorCmd pair for the current robot state.

    Ackermann (car) model — Motor A drives, Motor B steers.
    The MKH4.0 Lego build cannot turn in place; it must move and steer together.

    Behaviour:
      1. distance < arrive_threshold       → stop both motors.
      2. heading error ≤ 90° (target ahead) → drive forward + steer.
      3. heading error > 90° (target behind) → reverse + steer.
      4. error within steer_dead_zone_deg   → drive straight, no steer.
    """
    drive_speed: int     = cfg.get("drive_speed", 12288)
    turn_speed: int      = cfg.get("turn_speed", 12288)
    arrive_thresh: float = cfg.get("arrive_threshold_m", 0.15)
    dead_zone: float     = cfg.get("steer_dead_zone_deg", 10.0)

    scale = cfg.get("coord_scale", 1.0)
    dx = (state["target_x"] - state["robot_x"]) * scale
    dy = (state["target_y"] - state["robot_y"]) * scale
    distance = math.hypot(dx, dy)

    if distance < arrive_thresh:
        print("[NAV] Arrived at target — stopping.")
        return MotorCmd(), MotorCmd()

    bearing = math.degrees(math.atan2(dy, dx))
    heading = state.get("robot_heading", bearing)
    error = _angle_diff(bearing, heading)

    # Drive direction: forward when target is ahead (|error| ≤ 90°), else reverse.
    forward = abs(error) <= 90
    cmd_A = MotorCmd(speed=drive_speed, ccw=forward)

    # Steering: no steer inside dead zone, full steer outside.
    # Steering direction flips when reversing (car behaviour).
    if abs(error) < dead_zone:
        cmd_B = MotorCmd()
    else:
        steer_left = (error > 0) if forward else (error < 0)
        cmd_B = MotorCmd(speed=turn_speed, ccw=steer_left)

    return cmd_A, cmd_B


# ---------------------------------------------------------------------------
# Main driver
# ---------------------------------------------------------------------------

async def run(cfg: dict) -> None:
    ws_host: str = cfg.get("ws_host", "0.0.0.0")
    ws_port: int = cfg.get("ws_port", 8765)

    ctrl = MKH4Controller(cfg["device_name"])
    state: dict = {}
    shutdown = asyncio.Event()

    # --- WebSocket handler: receives coordinate updates from VR/SIGNAL team ---
    async def ws_handler(ws) -> None:
        addr = ws.remote_address
        print(f"[WS] Client connected: {addr}")
        try:
            async for raw in ws:
                try:
                    update = json.loads(raw)
                    state.update(update)
                    print(f"[WS] State → {state}")
                except json.JSONDecodeError:
                    print(f"[WS] Ignored bad JSON: {raw!r}")
        except websockets.exceptions.ConnectionClosed:
            print(f"[WS] Client disconnected: {addr}")

    # --- BLE control loop: translates state → motor commands at 10 Hz ---
    async def control_loop() -> None:
        connected = False
        try:
            print("[BLE] Scanning for hub — make sure it is powered on...")
            await ctrl.connect(on_notify=lambda s: print("NOTIFY:", s))
            await ctrl.initialize()
            connected = True
            print("[BLE] Hub ready — running coordinate control loop at 10 Hz")

            required = ("robot_x", "robot_y", "target_x", "target_y")
            while not shutdown.is_set():
                if all(k in state for k in required):
                    cmd_A, cmd_B = coords_to_motors(state, cfg)
                    await ctrl.set_speeds(cmd_A, cmd_B, MotorCmd(), MotorCmd())
                else:
                    await ctrl.stop_all()
                await asyncio.sleep(0.1)

        except RuntimeError as exc:
            print(f"[BLE] ERROR: {exc}")
            print("[BLE] Could not connect to hub. WebSocket server is still running.")
            print("[BLE] Restart the script with the hub powered on to enable motor control.")
        except asyncio.CancelledError:
            pass
        finally:
            if connected:
                try:
                    await ctrl.stop_all()
                except Exception:
                    pass
                await ctrl.disconnect()
                print("[BLE] Disconnected.")

    async with websockets.serve(ws_handler, ws_host, ws_port):
        print(f"[WS] Listening on ws://{ws_host}:{ws_port}")
        print("[WS] Send JSON with robot_x, robot_y, target_x, target_y to start moving.")
        ctl_task = asyncio.create_task(control_loop())
        try:
            await asyncio.Future()  # run until Ctrl-C
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
        finally:
            shutdown.set()
            await ctl_task


if __name__ == "__main__":
    with open("config.json", "r", encoding="utf-8") as f:
        config = json.load(f)
    try:
        asyncio.run(run(config))
    except KeyboardInterrupt:
        print("\n[INFO] Stopped.")

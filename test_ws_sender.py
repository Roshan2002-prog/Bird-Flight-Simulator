"""
test_ws_sender.py
Simulates the VR/SIGNAL team sending real-time coordinates.
Runs 5 scenarios back-to-back so you can watch the robot navigate each one.

Run coordinate_driver.py first in another terminal, then run this.
"""

import asyncio
import json
import math
import websockets

WS_URL = "ws://localhost:8765"

SPEED_M_PER_TICK  = 0.07   # approx metres the robot travels per 100 ms tick
TURN_DEG_PER_TICK = 18.0   # approx degrees heading changes per tick while steering
ARRIVE_THRESH     = 0.15   # metres — same as config.json arrive_threshold_m
DEAD_ZONE         = 10.0   # degrees — same as config.json steer_dead_zone_deg


def _angle_diff(target: float, current: float) -> float:
    d = (target - current) % 360.0
    return d - 360.0 if d > 180.0 else d


async def run_scenario(ws, name, start_x, start_y, start_heading, target_x, target_y, max_steps=80):
    print(f"\n{'='*55}")
    print(f"  SCENARIO : {name}")
    print(f"  Start    : ({start_x}, {start_y})  heading={start_heading}°")
    print(f"  Target   : ({target_x}, {target_y})")
    print(f"{'='*55}")

    rx, ry, hdg = float(start_x), float(start_y), float(start_heading)

    for step in range(max_steps):
        dx = target_x - rx
        dy = target_y - ry
        dist = math.hypot(dx, dy)

        if dist < ARRIVE_THRESH:
            state = {"robot_x": round(rx, 3), "robot_y": round(ry, 3),
                     "robot_heading": round(hdg, 1),
                     "target_x": target_x, "target_y": target_y}
            await ws.send(json.dumps(state))
            print(f"  t={step*0.1:.1f}s  ARRIVED  pos=({rx:.2f}, {ry:.2f})")
            await asyncio.sleep(0.8)   # brief pause before next scenario
            return

        bearing = math.degrees(math.atan2(dy, dx))
        error   = _angle_diff(bearing, hdg)
        forward = abs(error) <= 90

        # Simulate steering + movement (mirrors coordinate_driver logic)
        if abs(error) >= DEAD_ZONE:
            if forward:
                hdg += TURN_DEG_PER_TICK if error > 0 else -TURN_DEG_PER_TICK
            else:
                hdg += TURN_DEG_PER_TICK if error < 0 else -TURN_DEG_PER_TICK

        if forward:
            rx += SPEED_M_PER_TICK * math.cos(math.radians(hdg))
            ry += SPEED_M_PER_TICK * math.sin(math.radians(hdg))
        else:
            rx -= SPEED_M_PER_TICK * math.cos(math.radians(hdg))
            ry -= SPEED_M_PER_TICK * math.sin(math.radians(hdg))

        state = {"robot_x": round(rx, 3), "robot_y": round(ry, 3),
                 "robot_heading": round(hdg, 1),
                 "target_x": target_x, "target_y": target_y}
        await ws.send(json.dumps(state))

        action = "FWD+STEER-L" if (forward and error >  DEAD_ZONE) else \
                 "FWD+STEER-R" if (forward and error < -DEAD_ZONE) else \
                 "REV+STEER-L" if (not forward and error < -DEAD_ZONE) else \
                 "REV+STEER-R" if (not forward and error >  DEAD_ZONE) else \
                 "STRAIGHT"
        print(f"  t={step*0.1:4.1f}s  {action:12s}  pos=({rx:5.2f}, {ry:5.2f})  hdg={hdg:6.1f}°  dist={dist:.2f}m")
        await asyncio.sleep(0.1)

    print(f"  [TIMEOUT] Did not arrive in {max_steps * 0.1:.0f}s")


async def main():
    print(f"Connecting to {WS_URL} ...")
    async with websockets.connect(WS_URL) as ws:
        print("Connected. Starting scenarios.\n")

        # 1. Straight forward — robot faces East, target is 2m ahead
        await run_scenario(ws,
            name           = "1. Straight forward",
            start_x=0.0,  start_y=0.0,  start_heading=0.0,
            target_x=2.0, target_y=0.0)

        # 2. Turn left — robot faces East, target is directly North
        await run_scenario(ws,
            name           = "2. Turn left (target to the left)",
            start_x=0.0,  start_y=0.0,  start_heading=0.0,
            target_x=0.0, target_y=2.0)

        # 3. Turn right — robot faces East, target is directly South
        await run_scenario(ws,
            name           = "3. Turn right (target to the right)",
            start_x=0.0,  start_y=0.0,  start_heading=0.0,
            target_x=0.0, target_y=-2.0)

        # 4. U-turn — target is directly behind the robot
        await run_scenario(ws,
            name           = "4. U-turn (target behind)",
            start_x=0.0,  start_y=0.0,  start_heading=0.0,
            target_x=-2.0, target_y=0.0)

        # 5. Multi-waypoint path — robot visits 4 corners of a square
        print(f"\n{'='*55}")
        print(f"  SCENARIO : 5. Multi-waypoint square path")
        print(f"  Route    : (0,0) → (2,0) → (2,2) → (0,2) → (0,0)")
        print(f"{'='*55}")

        waypoints = [(2.0, 0.0), (2.0, 2.0), (0.0, 2.0), (0.0, 0.0)]
        rx, ry, hdg = 0.0, 0.0, 0.0

        for i, (tx, ty) in enumerate(waypoints):
            print(f"\n  >> Waypoint {i+1}: ({tx}, {ty})")
            for step in range(80):
                dx = tx - rx
                dy = ty - ry
                dist = math.hypot(dx, dy)

                if dist < ARRIVE_THRESH:
                    state = {"robot_x": round(rx, 3), "robot_y": round(ry, 3),
                             "robot_heading": round(hdg, 1),
                             "target_x": tx, "target_y": ty}
                    await ws.send(json.dumps(state))
                    print(f"  t={step*0.1:.1f}s  WAYPOINT REACHED  pos=({rx:.2f}, {ry:.2f})")
                    await asyncio.sleep(0.4)
                    break

                bearing = math.degrees(math.atan2(dy, dx))
                error   = _angle_diff(bearing, hdg)
                forward = abs(error) <= 90

                if abs(error) >= DEAD_ZONE:
                    if forward:
                        hdg += TURN_DEG_PER_TICK if error > 0 else -TURN_DEG_PER_TICK
                    else:
                        hdg += TURN_DEG_PER_TICK if error < 0 else -TURN_DEG_PER_TICK

                if forward:
                    rx += SPEED_M_PER_TICK * math.cos(math.radians(hdg))
                    ry += SPEED_M_PER_TICK * math.sin(math.radians(hdg))
                else:
                    rx -= SPEED_M_PER_TICK * math.cos(math.radians(hdg))
                    ry -= SPEED_M_PER_TICK * math.sin(math.radians(hdg))

                state = {"robot_x": round(rx, 3), "robot_y": round(ry, 3),
                         "robot_heading": round(hdg, 1),
                         "target_x": tx, "target_y": ty}
                await ws.send(json.dumps(state))
                print(f"  t={step*0.1:4.1f}s  pos=({rx:5.2f}, {ry:5.2f})  hdg={hdg:6.1f}°  dist={dist:.2f}m")
                await asyncio.sleep(0.1)

        print(f"\n{'='*55}")
        print("  ALL SCENARIOS COMPLETE — motors stopped.")
        print(f"{'='*55}\n")


if __name__ == "__main__":
    asyncio.run(main())

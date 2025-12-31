"""
Simple Android GPS Beacon Simulator
For testing without an actual Android app.
Run this on any computer connected to the Pi's network.
"""

import socket
import json
import time
import math
import argparse


def simulate_walking(
    start_lat: float,
    start_lon: float,
    target_ip: str,
    target_port: int = 5005,
    speed: float = 1.5,  # m/s, typical walking speed
    radius: float = 20.0,  # meters, circular path radius
    update_rate: float = 5.0  # Hz
):
    """
    Simulate a phone walking in a circle around a point.
    Useful for testing the rover's following behavior.
    """
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    print(f"Simulating GPS beacon to {target_ip}:{target_port}")
    print(f"Walking in {radius}m circle at {speed} m/s")
    print("Press Ctrl+C to stop")
    
    # Convert speed to angular velocity
    circumference = 2 * math.pi * radius
    angular_velocity = (speed / circumference) * 2 * math.pi  # radians per second
    
    angle = 0
    start_time = time.time()
    
    try:
        while True:
            # Calculate position on circle
            elapsed = time.time() - start_time
            angle = elapsed * angular_velocity
            
            # Offset in meters
            offset_x = radius * math.cos(angle)  # East-West
            offset_y = radius * math.sin(angle)  # North-South
            
            # Convert to lat/lon (rough approximation)
            # 1 degree lat ≈ 111,320 meters
            # 1 degree lon ≈ 111,320 * cos(lat) meters
            lat = start_lat + (offset_y / 111320)
            lon = start_lon + (offset_x / (111320 * math.cos(math.radians(start_lat))))
            
            # Calculate bearing (direction of travel)
            bearing = math.degrees(angle + math.pi / 2) % 360
            
            # Create payload
            payload = {
                "lat": lat,
                "lon": lon,
                "accuracy": 3.0,
                "speed": speed,
                "bearing": bearing,
                "timestamp": int(time.time() * 1000)
            }
            
            # Send UDP packet
            message = json.dumps(payload).encode('utf-8')
            sock.sendto(message, (target_ip, target_port))
            
            print(f"\rLat: {lat:.6f}, Lon: {lon:.6f}, Bearing: {bearing:.0f}°", end="")
            
            time.sleep(1.0 / update_rate)
            
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        sock.close()


def simulate_stationary(
    lat: float,
    lon: float,
    target_ip: str,
    target_port: int = 5005,
    update_rate: float = 5.0
):
    """
    Simulate a stationary phone.
    """
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    print(f"Simulating stationary beacon at ({lat}, {lon})")
    print(f"Sending to {target_ip}:{target_port}")
    print("Press Ctrl+C to stop")
    
    try:
        while True:
            payload = {
                "lat": lat,
                "lon": lon,
                "accuracy": 3.0,
                "speed": 0.0,
                "bearing": 0.0,
                "timestamp": int(time.time() * 1000)
            }
            
            message = json.dumps(payload).encode('utf-8')
            sock.sendto(message, (target_ip, target_port))
            
            print(".", end="", flush=True)
            time.sleep(1.0 / update_rate)
            
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        sock.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="GPS Beacon Simulator")
    parser.add_argument("--ip", default="192.168.4.1", help="Pi IP address")
    parser.add_argument("--port", type=int, default=5005, help="UDP port")
    parser.add_argument("--lat", type=float, default=14.5995, help="Start latitude")
    parser.add_argument("--lon", type=float, default=120.9842, help="Start longitude")
    parser.add_argument("--mode", choices=["walk", "stationary"], default="walk")
    parser.add_argument("--radius", type=float, default=20.0, help="Walking radius in meters")
    parser.add_argument("--speed", type=float, default=1.5, help="Walking speed in m/s")
    
    args = parser.parse_args()
    
    if args.mode == "walk":
        simulate_walking(
            args.lat, args.lon,
            args.ip, args.port,
            speed=args.speed,
            radius=args.radius
        )
    else:
        simulate_stationary(
            args.lat, args.lon,
            args.ip, args.port
        )

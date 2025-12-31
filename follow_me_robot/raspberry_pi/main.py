"""
Follow-Me Robot - Main Entry Point
Integrates all modules and runs the follow-me behavior.
"""

import time
import signal
import sys
from typing import Optional

from follow_me import GPSReader, Compass, PhoneReceiver, Navigator
from communication import SerialCommunication


class FollowMeRobot:
    """
    Main robot controller.
    
    Integrates:
    - GPS reading (rover position)
    - Compass (rover heading)
    - Phone receiver (target position)
    - Navigator (path calculation)
    - Serial communication (motor commands)
    """
    
    def __init__(self):
        # Configuration
        self.update_rate = 10  # Hz
        
        # Initialize components
        self.gps = GPSReader(
            port="/dev/serial0",  # NEO-6M on GPIO serial
            baudrate=9600
        )
        
        self.compass = Compass(
            bus_num=1,
            declination=-0.5  # Adjust for your location (Philippines ~-0.5°)
        )
        
        self.phone = PhoneReceiver(
            port=5005,
            timeout_seconds=3.0
        )
        
        self.navigator = Navigator(
            min_follow_distance=3.0,  # Stop within 3m
            max_follow_distance=30.0,
            heading_tolerance=10.0,
            max_throttle=60,  # Limit speed for safety
            steering_gain=1.5
        )
        
        self.serial = SerialCommunication(
            port="/dev/ttyAMA0",  # Pi 5 GPIO UART
            baudrate=115200
        )
        
        self._running = False
    
    def start(self) -> bool:
        """Start all subsystems."""
        print("=" * 50)
        print("FOLLOW-ME ROBOT")
        print("=" * 50)
        
        # Start GPS
        if not self.gps.start():
            print("[ERROR] Failed to start GPS")
            return False
        
        # Start compass
        if not self.compass.start():
            print("[WARNING] Compass failed, using GPS course instead")
        
        # Start phone receiver
        if not self.phone.start():
            print("[ERROR] Failed to start phone receiver")
            return False
        
        # Connect to Arduino
        if not self.serial.connect():
            print("[ERROR] Failed to connect to Arduino")
            return False
        
        print("=" * 50)
        print("All systems started. Waiting for phone...")
        print("=" * 50)
        
        return True
    
    def stop(self):
        """Stop all subsystems."""
        self._running = False
        
        # Stop motors first
        self.serial.stop()
        time.sleep(0.2)
        
        # Stop other components
        self.gps.stop()
        self.compass.stop()
        self.phone.stop()
        self.serial.disconnect()
        
        print("Robot stopped.")
    
    def run(self):
        """Main control loop."""
        self._running = True
        loop_period = 1.0 / self.update_rate
        
        # Wait for initial GPS fix
        print("Waiting for GPS fix...")
        gps_wait_start = time.time()
        while self._running and not self.gps.has_fix:
            if time.time() - gps_wait_start > 120:
                print("[WARNING] GPS timeout, continuing anyway...")
                break
            time.sleep(1)
            print(".", end="", flush=True)
        print()
        
        if self.gps.has_fix:
            pos = self.gps.get_position()
            print(f"GPS fix acquired: {pos.latitude:.6f}, {pos.longitude:.6f}")
        
        print("Entering main loop...")
        
        while self._running:
            loop_start = time.time()
            
            try:
                self._control_loop()
            except Exception as e:
                print(f"[ERROR] Control loop: {e}")
                self.serial.stop()
            
            # Maintain loop rate
            elapsed = time.time() - loop_start
            sleep_time = loop_period - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)
    
    def _control_loop(self):
        """Single control loop iteration."""
        # Check phone connection
        if not self.phone.is_connected:
            # No phone data, stop
            self.serial.stop()
            print("[WAIT] No phone signal...")
            return
        
        # Get current positions
        rover_gps = self.gps.get_position()
        phone_gps = self.phone.get_position()
        heading = self.compass.get_heading()
        
        # Use GPS course if compass not working
        if rover_gps and rover_gps.speed > 0.5:
            heading = rover_gps.course  # Use GPS course when moving
        
        # Need valid data to navigate
        if not rover_gps or not phone_gps:
            self.serial.stop()
            print("[WAIT] Waiting for GPS data...")
            return
        
        # Calculate navigation command
        command = self.navigator.calculate_command(
            rover_lat=rover_gps.latitude,
            rover_lon=rover_gps.longitude,
            rover_heading=heading,
            target_lat=phone_gps.latitude,
            target_lon=phone_gps.longitude
        )
        
        # Send to Arduino
        self.serial.send_drive_command(command.throttle, command.steering)
        
        # Status output
        distance = self.navigator.haversine_distance(
            rover_gps.latitude, rover_gps.longitude,
            phone_gps.latitude, phone_gps.longitude
        )
        print(f"[{command.state.value.upper()}] "
              f"Dist: {distance:.1f}m | "
              f"Throttle: {command.throttle:+4d}% | "
              f"Steering: {command.steering:+4d}%")


def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully."""
    print("\nShutdown signal received...")
    if robot:
        robot.stop()
    sys.exit(0)


# Global for signal handler
robot: Optional[FollowMeRobot] = None


def main():
    global robot
    
    # Setup signal handler
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Create and start robot
    robot = FollowMeRobot()
    
    if robot.start():
        try:
            robot.run()
        finally:
            robot.stop()
    else:
        print("Failed to start robot.")
        sys.exit(1)


if __name__ == "__main__":
    main()

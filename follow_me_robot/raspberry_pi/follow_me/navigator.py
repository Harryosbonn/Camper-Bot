"""
Follow-Me Module - Navigator
Core navigation logic: calculates distance, bearing, and motor commands.
"""

import math
import time
from dataclasses import dataclass
from typing import Optional, Tuple
from enum import Enum


class RobotState(Enum):
    """Robot operational states."""
    STOPPED = "stopped"
    FOLLOWING = "following"
    TURNING = "turning"
    WAITING = "waiting"  # Phone connected but too close


@dataclass
class NavigationCommand:
    """Command to send to drive module."""
    throttle: int  # -100 to 100 (negative = reverse)
    steering: int  # -100 to 100 (negative = left, positive = right)
    state: RobotState


class Navigator:
    """
    Navigation logic for follow-me behavior.
    
    Uses GPS positions and compass heading to calculate
    steering and throttle commands.
    """
    
    # Earth radius in meters
    EARTH_RADIUS = 6371000
    
    def __init__(
        self,
        min_follow_distance: float = 3.0,
        max_follow_distance: float = 50.0,
        heading_tolerance: float = 10.0,
        max_throttle: int = 80,
        turn_throttle: int = 40,
        steering_gain: float = 2.0
    ):
        """
        Initialize navigator.
        
        Args:
            min_follow_distance: Stop when closer than this (meters)
            max_follow_distance: Max distance before full throttle (meters)
            heading_tolerance: Acceptable heading error (degrees)
            max_throttle: Maximum throttle value (0-100)
            turn_throttle: Throttle while turning significantly (0-100)
            steering_gain: How aggressively to steer (higher = sharper turns)
        """
        self.min_follow_distance = min_follow_distance
        self.max_follow_distance = max_follow_distance
        self.heading_tolerance = heading_tolerance
        self.max_throttle = max_throttle
        self.turn_throttle = turn_throttle
        self.steering_gain = steering_gain
        
        self._last_command_time = 0
        self._command_rate_limit = 0.1  # 10Hz max
    
    def calculate_command(
        self,
        rover_lat: float,
        rover_lon: float,
        rover_heading: float,
        target_lat: float,
        target_lon: float
    ) -> NavigationCommand:
        """
        Calculate navigation command to reach target.
        
        Args:
            rover_lat: Rover's current latitude
            rover_lon: Rover's current longitude
            rover_heading: Rover's current heading (0-360, 0=North)
            target_lat: Target (phone) latitude
            target_lon: Target (phone) longitude
        
        Returns:
            NavigationCommand with throttle, steering, and state
        """
        # Calculate distance to target
        distance = self.haversine_distance(rover_lat, rover_lon, target_lat, target_lon)
        
        # Calculate bearing to target
        target_bearing = self.calculate_bearing(rover_lat, rover_lon, target_lat, target_lon)
        
        # Calculate heading error (how much we need to turn)
        heading_error = self.normalize_angle(target_bearing - rover_heading)
        
        # Debug output
        print(f"[Nav] Distance: {distance:.1f}m, Bearing: {target_bearing:.0f}°, "
              f"Heading: {rover_heading:.0f}°, Error: {heading_error:.0f}°")
        
        # Determine state and commands
        if distance < self.min_follow_distance:
            # Close enough, stop
            return NavigationCommand(
                throttle=0,
                steering=0,
                state=RobotState.WAITING
            )
        
        # Calculate steering (-100 to 100)
        # Positive heading_error = turn right, negative = turn left
        steering = int(self.clamp(heading_error * self.steering_gain, -100, 100))
        
        # Calculate throttle based on distance and heading error
        if abs(heading_error) > 45:
            # Large heading error - turn in place or very slow
            throttle = self.turn_throttle // 2
            state = RobotState.TURNING
        elif abs(heading_error) > self.heading_tolerance:
            # Moderate heading error - reduced speed while turning
            throttle = self.turn_throttle
            state = RobotState.TURNING
        else:
            # On course - speed based on distance
            # Linear ramp from 0 to max_throttle based on distance
            throttle_ratio = min(1.0, (distance - self.min_follow_distance) / 
                                (self.max_follow_distance - self.min_follow_distance))
            throttle = int(self.max_throttle * (0.3 + 0.7 * throttle_ratio))
            state = RobotState.FOLLOWING
        
        return NavigationCommand(
            throttle=throttle,
            steering=steering,
            state=state
        )
    
    @staticmethod
    def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculate distance between two GPS coordinates in meters.
        
        Uses the Haversine formula for accurate great-circle distance.
        """
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lat = math.radians(lat2 - lat1)
        delta_lon = math.radians(lon2 - lon1)
        
        a = (math.sin(delta_lat / 2) ** 2 +
             math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        
        return Navigator.EARTH_RADIUS * c
    
    @staticmethod
    def calculate_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculate bearing from point 1 to point 2.
        
        Returns:
            Bearing in degrees (0-360, 0=North, 90=East)
        """
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lon = math.radians(lon2 - lon1)
        
        x = math.sin(delta_lon) * math.cos(lat2_rad)
        y = (math.cos(lat1_rad) * math.sin(lat2_rad) -
             math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(delta_lon))
        
        bearing = math.atan2(x, y)
        bearing_deg = math.degrees(bearing)
        
        # Normalize to 0-360
        return (bearing_deg + 360) % 360
    
    @staticmethod
    def normalize_angle(angle: float) -> float:
        """
        Normalize angle to -180 to 180 range.
        
        This gives the shortest turn direction.
        """
        while angle > 180:
            angle -= 360
        while angle < -180:
            angle += 360
        return angle
    
    @staticmethod
    def clamp(value: float, min_val: float, max_val: float) -> float:
        """Clamp value to range."""
        return max(min_val, min(max_val, value))


# For testing
if __name__ == "__main__":
    nav = Navigator()
    
    # Test case: rover at origin, facing north, target to the northeast
    rover_lat, rover_lon = 14.0, 120.0
    rover_heading = 0  # Facing north
    
    # Target ~100m to the northeast
    target_lat = 14.0007  # ~70m north
    target_lon = 120.0007  # ~70m east
    
    distance = nav.haversine_distance(rover_lat, rover_lon, target_lat, target_lon)
    bearing = nav.calculate_bearing(rover_lat, rover_lon, target_lat, target_lon)
    
    print(f"Distance to target: {distance:.1f}m")
    print(f"Bearing to target: {bearing:.1f}°")
    
    cmd = nav.calculate_command(rover_lat, rover_lon, rover_heading, target_lat, target_lon)
    print(f"Command: throttle={cmd.throttle}, steering={cmd.steering}, state={cmd.state}")

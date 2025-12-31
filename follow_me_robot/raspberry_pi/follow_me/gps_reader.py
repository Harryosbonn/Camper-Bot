"""
Follow-Me Module - GPS Reader
Reads GPS coordinates from NEO-6M module via serial UART.
"""

import serial
import pynmea2
import threading
import time
from dataclasses import dataclass
from typing import Optional, Callable


@dataclass
class GPSData:
    """GPS position data."""
    latitude: float
    longitude: float
    altitude: float
    speed: float  # Speed in m/s
    course: float  # Course over ground in degrees
    satellites: int
    fix_quality: int
    timestamp: float  # Unix timestamp


class GPSReader:
    """
    Reads GPS data from NEO-6M module.
    
    Connect NEO-6M TX to Pi GPIO 10 (RX on /dev/ttyS0 or /dev/serial0)
    """
    
    def __init__(
        self,
        port: str = "/dev/serial0",
        baudrate: int = 9600,
        callback: Optional[Callable[[GPSData], None]] = None
    ):
        """
        Initialize GPS reader.
        
        Args:
            port: Serial port for GPS module
            baudrate: Baud rate (NEO-6M default is 9600)
            callback: Optional callback function for new GPS data
        """
        self.port = port
        self.baudrate = baudrate
        self.callback = callback
        
        self._serial: Optional[serial.Serial] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._current_data: Optional[GPSData] = None
        self._lock = threading.Lock()
        
    def start(self) -> bool:
        """Start reading GPS data in background thread."""
        try:
            self._serial = serial.Serial(
                self.port,
                self.baudrate,
                timeout=1
            )
            self._running = True
            self._thread = threading.Thread(target=self._read_loop, daemon=True)
            self._thread.start()
            print(f"[GPS] Started on {self.port}")
            return True
        except Exception as e:
            print(f"[GPS] Failed to start: {e}")
            return False
    
    def stop(self):
        """Stop GPS reading."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        if self._serial:
            self._serial.close()
        print("[GPS] Stopped")
    
    def get_position(self) -> Optional[GPSData]:
        """Get the latest GPS position."""
        with self._lock:
            return self._current_data
    
    def _read_loop(self):
        """Background thread to read GPS NMEA sentences."""
        # Temporary storage for building complete GPS data
        temp_lat = None
        temp_lon = None
        temp_alt = 0.0
        temp_speed = 0.0
        temp_course = 0.0
        temp_sats = 0
        temp_fix = 0
        
        while self._running:
            try:
                line = self._serial.readline().decode('ascii', errors='replace').strip()
                
                if not line.startswith('$'):
                    continue
                
                try:
                    msg = pynmea2.parse(line)
                except pynmea2.ParseError:
                    continue
                
                # GGA - Essential fix data (position, quality, satellites)
                if isinstance(msg, pynmea2.GGA):
                    if msg.latitude and msg.longitude:
                        temp_lat = msg.latitude
                        temp_lon = msg.longitude
                        temp_alt = float(msg.altitude) if msg.altitude else 0.0
                        temp_sats = int(msg.num_sats) if msg.num_sats else 0
                        temp_fix = int(msg.gps_qual) if msg.gps_qual else 0
                
                # RMC - Recommended minimum (speed, course)
                elif isinstance(msg, pynmea2.RMC):
                    if msg.latitude and msg.longitude:
                        temp_lat = msg.latitude
                        temp_lon = msg.longitude
                        # Speed in knots, convert to m/s
                        temp_speed = float(msg.spd_over_grnd) * 0.514444 if msg.spd_over_grnd else 0.0
                        temp_course = float(msg.true_course) if msg.true_course else 0.0
                
                # VTG - Course and speed
                elif isinstance(msg, pynmea2.VTG):
                    temp_course = float(msg.true_track) if msg.true_track else temp_course
                    # Speed in km/h, convert to m/s
                    if msg.spd_over_grnd_kmph:
                        temp_speed = float(msg.spd_over_grnd_kmph) / 3.6
                
                # Build GPS data if we have valid position
                if temp_lat is not None and temp_lon is not None and temp_fix > 0:
                    gps_data = GPSData(
                        latitude=temp_lat,
                        longitude=temp_lon,
                        altitude=temp_alt,
                        speed=temp_speed,
                        course=temp_course,
                        satellites=temp_sats,
                        fix_quality=temp_fix,
                        timestamp=time.time()
                    )
                    
                    with self._lock:
                        self._current_data = gps_data
                    
                    if self.callback:
                        self.callback(gps_data)
                        
            except Exception as e:
                print(f"[GPS] Read error: {e}")
                time.sleep(0.1)
    
    @property
    def has_fix(self) -> bool:
        """Check if GPS has a valid fix."""
        data = self.get_position()
        return data is not None and data.fix_quality > 0


# For testing
if __name__ == "__main__":
    def on_gps_data(data: GPSData):
        print(f"Lat: {data.latitude:.6f}, Lon: {data.longitude:.6f}, "
              f"Sats: {data.satellites}, Fix: {data.fix_quality}")
    
    gps = GPSReader(callback=on_gps_data)
    if gps.start():
        try:
            print("Reading GPS... (Ctrl+C to stop)")
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            gps.stop()

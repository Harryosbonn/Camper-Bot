"""
Follow-Me Module - Compass (MPU9250 Magnetometer)
Reads heading/bearing from MPU9250 9-axis IMU via I2C.
"""

import smbus2
import math
import time
import threading
from typing import Optional, Tuple


class Compass:
    """
    Reads compass heading from MPU9250 magnetometer.
    
    Connect MPU9250:
    - SDA to Pi GPIO 2 (Pin 3)
    - SCL to Pi GPIO 3 (Pin 5)
    - VCC to 3.3V
    - GND to GND
    """
    
    # MPU9250 registers
    MPU9250_ADDR = 0x68
    AK8963_ADDR = 0x0C  # Magnetometer I2C address
    
    # MPU9250 registers
    PWR_MGMT_1 = 0x6B
    INT_PIN_CFG = 0x37
    
    # AK8963 (magnetometer) registers
    AK8963_CNTL1 = 0x0A
    AK8963_ST1 = 0x02
    AK8963_HXL = 0x03
    AK8963_ASAX = 0x10
    
    def __init__(
        self,
        bus_num: int = 1,
        declination: float = 0.0
    ):
        """
        Initialize compass.
        
        Args:
            bus_num: I2C bus number (1 for Pi)
            declination: Magnetic declination for your location (degrees)
                        Find at: https://www.ngdc.noaa.gov/geomag/calculators/magcalc.shtml
        """
        self.bus_num = bus_num
        self.declination = declination
        
        self._bus: Optional[smbus2.SMBus] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._heading = 0.0
        self._lock = threading.Lock()
        
        # Magnetometer calibration (adjust based on your environment)
        self._mag_offset = (0, 0, 0)
        self._mag_scale = (1, 1, 1)
        
        # Sensitivity adjustment values
        self._mag_sensitivity = (1, 1, 1)
    
    def start(self) -> bool:
        """Initialize and start compass readings."""
        try:
            self._bus = smbus2.SMBus(self.bus_num)
            
            # Wake up MPU9250
            self._bus.write_byte_data(self.MPU9250_ADDR, self.PWR_MGMT_1, 0x00)
            time.sleep(0.1)
            
            # Enable I2C bypass to access magnetometer directly
            self._bus.write_byte_data(self.MPU9250_ADDR, self.INT_PIN_CFG, 0x02)
            time.sleep(0.1)
            
            # Read magnetometer sensitivity adjustment values
            self._bus.write_byte_data(self.AK8963_ADDR, self.AK8963_CNTL1, 0x00)
            time.sleep(0.01)
            self._bus.write_byte_data(self.AK8963_ADDR, self.AK8963_CNTL1, 0x0F)  # Fuse ROM access
            time.sleep(0.01)
            
            asa = self._bus.read_i2c_block_data(self.AK8963_ADDR, self.AK8963_ASAX, 3)
            self._mag_sensitivity = tuple((((asa[i] - 128) / 256.0) + 1.0) for i in range(3))
            
            # Set magnetometer to continuous measurement mode 2 (100Hz)
            self._bus.write_byte_data(self.AK8963_ADDR, self.AK8963_CNTL1, 0x00)
            time.sleep(0.01)
            self._bus.write_byte_data(self.AK8963_ADDR, self.AK8963_CNTL1, 0x16)  # 16-bit, 100Hz
            time.sleep(0.01)
            
            # Start reading thread
            self._running = True
            self._thread = threading.Thread(target=self._read_loop, daemon=True)
            self._thread.start()
            
            print("[Compass] Started on I2C bus", self.bus_num)
            return True
            
        except Exception as e:
            print(f"[Compass] Failed to start: {e}")
            return False
    
    def stop(self):
        """Stop compass readings."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        if self._bus:
            self._bus.close()
        print("[Compass] Stopped")
    
    def get_heading(self) -> float:
        """
        Get current compass heading.
        
        Returns:
            Heading in degrees (0-360, 0=North, 90=East)
        """
        with self._lock:
            return self._heading
    
    def _read_magnetometer(self) -> Optional[Tuple[float, float, float]]:
        """Read raw magnetometer values."""
        try:
            # Check if data is ready
            status = self._bus.read_byte_data(self.AK8963_ADDR, self.AK8963_ST1)
            if not (status & 0x01):
                return None
            
            # Read magnetometer data (6 bytes: XL, XH, YL, YH, ZL, ZH)
            data = self._bus.read_i2c_block_data(self.AK8963_ADDR, self.AK8963_HXL, 7)
            
            # Check for overflow
            if data[6] & 0x08:
                return None
            
            # Convert to signed values
            mx = self._to_signed(data[1] << 8 | data[0])
            my = self._to_signed(data[3] << 8 | data[2])
            mz = self._to_signed(data[5] << 8 | data[4])
            
            # Apply sensitivity adjustment
            mx *= self._mag_sensitivity[0]
            my *= self._mag_sensitivity[1]
            mz *= self._mag_sensitivity[2]
            
            # Apply calibration
            mx = (mx - self._mag_offset[0]) * self._mag_scale[0]
            my = (my - self._mag_offset[1]) * self._mag_scale[1]
            mz = (mz - self._mag_offset[2]) * self._mag_scale[2]
            
            return (mx, my, mz)
            
        except Exception as e:
            print(f"[Compass] Read error: {e}")
            return None
    
    def _to_signed(self, value: int) -> int:
        """Convert unsigned 16-bit to signed."""
        if value >= 0x8000:
            return value - 0x10000
        return value
    
    def _read_loop(self):
        """Background thread to read compass."""
        while self._running:
            try:
                mag = self._read_magnetometer()
                if mag:
                    mx, my, mz = mag
                    
                    # Calculate heading (assuming sensor is level)
                    # Note: MPU9250 axes may need adjustment based on mounting
                    heading = math.atan2(my, mx) * (180.0 / math.pi)
                    
                    # Add declination
                    heading += self.declination
                    
                    # Normalize to 0-360
                    if heading < 0:
                        heading += 360
                    elif heading >= 360:
                        heading -= 360
                    
                    with self._lock:
                        self._heading = heading
                
                time.sleep(0.02)  # ~50Hz
                
            except Exception as e:
                print(f"[Compass] Loop error: {e}")
                time.sleep(0.1)
    
    def calibrate(self, duration: int = 30):
        """
        Run calibration routine. Rotate the sensor 360° slowly during calibration.
        
        Args:
            duration: Calibration duration in seconds
        """
        print(f"[Compass] Starting calibration for {duration} seconds...")
        print("[Compass] Rotate the robot slowly 360° in all axes...")
        
        samples = []
        start_time = time.time()
        
        while time.time() - start_time < duration:
            mag = self._read_magnetometer()
            if mag:
                samples.append(mag)
            time.sleep(0.05)
        
        if len(samples) < 100:
            print("[Compass] Not enough samples for calibration")
            return
        
        # Calculate hard iron offset (center of the ellipsoid)
        min_x = min(s[0] for s in samples)
        max_x = max(s[0] for s in samples)
        min_y = min(s[1] for s in samples)
        max_y = max(s[1] for s in samples)
        min_z = min(s[2] for s in samples)
        max_z = max(s[2] for s in samples)
        
        offset_x = (max_x + min_x) / 2
        offset_y = (max_y + min_y) / 2
        offset_z = (max_z + min_z) / 2
        
        # Calculate soft iron scale
        range_x = (max_x - min_x) / 2
        range_y = (max_y - min_y) / 2
        range_z = (max_z - min_z) / 2
        avg_range = (range_x + range_y + range_z) / 3
        
        scale_x = avg_range / range_x if range_x > 0 else 1
        scale_y = avg_range / range_y if range_y > 0 else 1
        scale_z = avg_range / range_z if range_z > 0 else 1
        
        self._mag_offset = (offset_x, offset_y, offset_z)
        self._mag_scale = (scale_x, scale_y, scale_z)
        
        print(f"[Compass] Calibration complete!")
        print(f"[Compass] Offset: {self._mag_offset}")
        print(f"[Compass] Scale: {self._mag_scale}")


# For testing
if __name__ == "__main__":
    compass = Compass(declination=0.0)  # Set your local declination
    
    if compass.start():
        try:
            print("Reading compass... (Ctrl+C to stop)")
            while True:
                heading = compass.get_heading()
                direction = ""
                if heading < 22.5 or heading >= 337.5:
                    direction = "N"
                elif heading < 67.5:
                    direction = "NE"
                elif heading < 112.5:
                    direction = "E"
                elif heading < 157.5:
                    direction = "SE"
                elif heading < 202.5:
                    direction = "S"
                elif heading < 247.5:
                    direction = "SW"
                elif heading < 292.5:
                    direction = "W"
                else:
                    direction = "NW"
                
                print(f"Heading: {heading:.1f}° ({direction})")
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            compass.stop()

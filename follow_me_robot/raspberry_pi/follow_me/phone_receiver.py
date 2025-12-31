"""
Follow-Me Module - Phone GPS Receiver
Receives GPS coordinates from Android phone via UDP broadcast.
"""

import socket
import json
import threading
import time
from dataclasses import dataclass
from typing import Optional, Callable


@dataclass
class PhoneGPSData:
    """GPS data received from phone."""
    latitude: float
    longitude: float
    accuracy: float  # Accuracy in meters
    speed: float  # Speed in m/s
    bearing: float  # Bearing in degrees
    timestamp: float  # Unix timestamp


class PhoneReceiver:
    """
    UDP server to receive GPS data from Android phone.
    
    The phone should broadcast JSON packets to this server.
    Expected JSON format:
    {
        "lat": 14.5995,
        "lon": 120.9842,
        "accuracy": 3.5,
        "speed": 1.2,
        "bearing": 45.0,
        "timestamp": 1703865600000
    }
    """
    
    def __init__(
        self,
        port: int = 5005,
        callback: Optional[Callable[[PhoneGPSData], None]] = None,
        timeout_seconds: float = 5.0
    ):
        """
        Initialize phone receiver.
        
        Args:
            port: UDP port to listen on
            callback: Optional callback for new phone data
            timeout_seconds: Time after which phone is considered disconnected
        """
        self.port = port
        self.callback = callback
        self.timeout_seconds = timeout_seconds
        
        self._socket: Optional[socket.socket] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._current_data: Optional[PhoneGPSData] = None
        self._last_update: float = 0
        self._lock = threading.Lock()
    
    def start(self) -> bool:
        """Start listening for phone GPS data."""
        try:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind(('0.0.0.0', self.port))
            self._socket.settimeout(1.0)
            
            self._running = True
            self._thread = threading.Thread(target=self._receive_loop, daemon=True)
            self._thread.start()
            
            print(f"[Phone] Listening on UDP port {self.port}")
            return True
            
        except Exception as e:
            print(f"[Phone] Failed to start: {e}")
            return False
    
    def stop(self):
        """Stop listening."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        if self._socket:
            self._socket.close()
        print("[Phone] Stopped")
    
    def get_position(self) -> Optional[PhoneGPSData]:
        """Get the latest phone GPS position."""
        with self._lock:
            return self._current_data
    
    @property
    def is_connected(self) -> bool:
        """Check if phone is actively sending data."""
        return (time.time() - self._last_update) < self.timeout_seconds
    
    @property
    def seconds_since_update(self) -> float:
        """Get seconds since last phone update."""
        return time.time() - self._last_update
    
    def _receive_loop(self):
        """Background thread to receive UDP packets."""
        while self._running:
            try:
                data, addr = self._socket.recvfrom(1024)
                
                try:
                    payload = json.loads(data.decode('utf-8'))
                    
                    phone_data = PhoneGPSData(
                        latitude=float(payload.get('lat', 0)),
                        longitude=float(payload.get('lon', 0)),
                        accuracy=float(payload.get('accuracy', 0)),
                        speed=float(payload.get('speed', 0)),
                        bearing=float(payload.get('bearing', 0)),
                        timestamp=float(payload.get('timestamp', time.time() * 1000)) / 1000
                    )
                    
                    with self._lock:
                        self._current_data = phone_data
                        self._last_update = time.time()
                    
                    if self.callback:
                        self.callback(phone_data)
                        
                except (json.JSONDecodeError, KeyError, ValueError) as e:
                    print(f"[Phone] Invalid packet: {e}")
                    
            except socket.timeout:
                # Normal timeout, continue loop
                pass
            except Exception as e:
                if self._running:
                    print(f"[Phone] Receive error: {e}")
                    time.sleep(0.1)


# For testing
if __name__ == "__main__":
    def on_phone_data(data: PhoneGPSData):
        print(f"Phone: Lat={data.latitude:.6f}, Lon={data.longitude:.6f}, "
              f"Speed={data.speed:.1f}m/s, Bearing={data.bearing:.0f}°")
    
    receiver = PhoneReceiver(callback=on_phone_data)
    
    if receiver.start():
        try:
            print("Waiting for phone data... (Ctrl+C to stop)")
            print("Send UDP JSON to port 5005")
            while True:
                if receiver.is_connected:
                    print(f"  Phone connected ({receiver.seconds_since_update:.1f}s ago)")
                else:
                    print("  Phone disconnected")
                time.sleep(2)
        except KeyboardInterrupt:
            pass
        finally:
            receiver.stop()

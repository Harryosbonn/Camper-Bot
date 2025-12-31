"""
Communication Module - Serial Communication with Arduino
Sends throttle/steering commands to Arduino Mega via UART.
"""

import serial
import threading
import time
from typing import Optional
from dataclasses import dataclass


@dataclass
class DriveCommand:
    """Drive command sent to Arduino."""
    throttle: int  # -100 to 100
    steering: int  # -100 to 100


class SerialCommunication:
    """
    Serial communication with Arduino Mega for motor control.
    
    Protocol:
    - Commands sent as: "T<throttle>,S<steering>\n"
    - Example: "T50,S-20\n" = 50% throttle, 20% left steering
    - Arduino responds with "OK" or "ERR"
    
    Connect:
    - Pi GPIO 14 (TX) → Arduino Mega RX1 (Pin 19)
    - Pi GPIO 15 (RX) → Arduino Mega TX1 (Pin 18)
    - Common GND
    """
    
    def __init__(
        self,
        port: str = "/dev/ttyAMA0",
        baudrate: int = 115200,
        timeout: float = 0.1
    ):
        """
        Initialize serial communication.
        
        Args:
            port: Serial port (Pi 5 uses /dev/ttyAMA0 for GPIO UART)
            baudrate: Baud rate (must match Arduino)
            timeout: Read timeout in seconds
        """
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        
        self._serial: Optional[serial.Serial] = None
        self._lock = threading.Lock()
        self._connected = False
        
        # Rate limiting
        self._last_command_time = 0
        self._min_command_interval = 0.05  # 20Hz max
        
        # Last sent command for status
        self._last_command: Optional[DriveCommand] = None
    
    def connect(self) -> bool:
        """Open serial connection to Arduino."""
        try:
            self._serial = serial.Serial(
                self.port,
                self.baudrate,
                timeout=self.timeout
            )
            time.sleep(2)  # Wait for Arduino to reset after serial connection
            
            # Clear any buffered data
            self._serial.reset_input_buffer()
            self._serial.reset_output_buffer()
            
            # Send test command
            self._connected = self._send_command(0, 0)
            
            if self._connected:
                print(f"[Serial] Connected to Arduino on {self.port}")
            return self._connected
            
        except Exception as e:
            print(f"[Serial] Connection failed: {e}")
            return False
    
    def disconnect(self):
        """Close serial connection."""
        if self._serial:
            # Send stop command before disconnecting
            self._send_command(0, 0)
            self._serial.close()
        self._connected = False
        print("[Serial] Disconnected")
    
    @property
    def is_connected(self) -> bool:
        """Check if connected to Arduino."""
        return self._connected and self._serial and self._serial.is_open
    
    def send_drive_command(self, throttle: int, steering: int) -> bool:
        """
        Send drive command to Arduino.
        
        Args:
            throttle: -100 (full reverse) to 100 (full forward)
            steering: -100 (full left) to 100 (full right)
        
        Returns:
            True if command was sent successfully
        """
        # Rate limiting
        now = time.time()
        if now - self._last_command_time < self._min_command_interval:
            return True  # Skip, not an error
        
        # Clamp values
        throttle = max(-100, min(100, throttle))
        steering = max(-100, min(100, steering))
        
        success = self._send_command(throttle, steering)
        
        if success:
            self._last_command = DriveCommand(throttle, steering)
            self._last_command_time = now
        
        return success
    
    def stop(self) -> bool:
        """Send emergency stop command."""
        return self._send_command(0, 0)
    
    def _send_command(self, throttle: int, steering: int) -> bool:
        """Internal method to send command."""
        if not self._serial:
            return False
        
        try:
            with self._lock:
                # Format: "T<throttle>,S<steering>\n"
                command = f"T{throttle},S{steering}\n"
                self._serial.write(command.encode('utf-8'))
                self._serial.flush()
                
                # Wait for response (optional, can be disabled for speed)
                response = self._serial.readline().decode('utf-8', errors='ignore').strip()
                
                if response == "OK":
                    return True
                elif response == "":
                    # No response, assume success (Arduino might be busy)
                    return True
                else:
                    print(f"[Serial] Unexpected response: {response}")
                    return True  # Still consider it sent
                    
        except Exception as e:
            print(f"[Serial] Send error: {e}")
            self._connected = False
            return False
    
    def get_last_command(self) -> Optional[DriveCommand]:
        """Get the last successfully sent command."""
        return self._last_command


# For testing
if __name__ == "__main__":
    comm = SerialCommunication()
    
    if comm.connect():
        try:
            print("Testing motor commands... (Ctrl+C to stop)")
            
            # Test forward
            print("Forward 50%")
            comm.send_drive_command(50, 0)
            time.sleep(2)
            
            # Test turn right
            print("Turn right")
            comm.send_drive_command(30, 50)
            time.sleep(2)
            
            # Test turn left
            print("Turn left")
            comm.send_drive_command(30, -50)
            time.sleep(2)
            
            # Stop
            print("Stop")
            comm.stop()
            
        except KeyboardInterrupt:
            pass
        finally:
            comm.stop()
            comm.disconnect()

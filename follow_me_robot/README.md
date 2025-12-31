# Follow-Me Robot System

GPS-based phone-following robot using Raspberry Pi 5 + Arduino Mega.

## Project Structure

```
follow_me_robot/
├── raspberry_pi/          # Module 1: Follow-Me (runs on Pi 5)
│   ├── main.py            # Main entry point
│   ├── follow_me/         # Follow-me module
│   │   ├── __init__.py
│   │   ├── gps_reader.py      # NEO-6M GPS interface
│   │   ├── compass.py         # MPU9250 magnetometer
│   │   ├── phone_receiver.py  # UDP receiver for phone GPS
│   │   └── navigator.py       # Navigation logic
│   ├── communication/
│   │   ├── __init__.py
│   │   └── serial_comm.py     # Arduino communication
│   └── requirements.txt
│
└── arduino_mega/          # Module 2: Drive & Steering
    └── drive_steering/
        └── drive_steering.ino # Motor/servo control
```

## Hardware Wiring

### Raspberry Pi 5 Connections
| Pi 5 Pin | Connected To |
|----------|--------------|
| GPIO 14 (TX) | Arduino Mega RX1 (Pin 19) |
| GPIO 15 (RX) | Arduino Mega TX1 (Pin 18) |
| GPIO 2 (SDA) | MPU9250 SDA |
| GPIO 3 (SCL) | MPU9250 SCL |
| GPIO 10 (RX) | NEO-6M TX |
| 3.3V | NEO-6M VCC, MPU9250 VCC |
| GND | Common Ground |

### Arduino Mega Connections
| Mega Pin | Connected To |
|----------|--------------|
| Pin 18 (TX1) | Pi 5 GPIO 15 (RX) |
| Pin 19 (RX1) | Pi 5 GPIO 14 (TX) |
| Pin 9 (PWM) | ESC Signal (throttle) |
| Pin 10 (PWM) | Servo Signal (steering) |
| GND | ESC GND, Servo GND, UBEC GND |
| VIN | UBEC 5V Output |

### Power Distribution
```
LiPo 7.4V ──┬──► ESC (motor power + BEC for servo)
            │
            └──► UBEC 6A ──► Pi 5 (5V 3A)
                         └──► Arduino Mega (5V)
```

## Quick Start

1. Upload `drive_steering.ino` to Arduino Mega
2. Install Pi dependencies: `pip install -r requirements.txt`
3. Run on Pi: `python main.py`
4. Connect phone to Pi's hotspot, run beacon app

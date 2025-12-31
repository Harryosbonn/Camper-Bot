/*
 * DRIVE & STEERING MODULE
 * Arduino Mega - Motor and Servo Control
 * 
 * Receives commands from Raspberry Pi via Serial1:
 *   Format: "T<throttle>,S<steering>\n"
 *   Example: "T50,S-20\n" = 50% throttle, 20% left steering
 * 
 * Hardware:
 *   - NEEBRC 550 35T DC Motor via 320A Dual ESC
 *   - 20KG Metal Gear Servo for steering
 *   - Communication via Serial1 (TX1=18, RX1=19)
 * 
 * Wiring:
 *   Pin 9 (PWM)  -> ESC Signal (throttle)
 *   Pin 10 (PWM) -> Servo Signal (steering)
 *   Pin 18 (TX1) -> Pi GPIO 15 (RX)
 *   Pin 19 (RX1) -> Pi GPIO 14 (TX)
 */

#include <Servo.h>

// ============ PIN CONFIGURATION ============
const int ESC_PIN = 9;      // PWM for ESC throttle
const int SERVO_PIN = 10;   // PWM for steering servo

// ============ ESC CONFIGURATION ============
// ESC uses standard servo PWM: 1000-2000us
// 1500us = neutral/stop, <1500 = reverse, >1500 = forward
const int ESC_MIN = 1000;      // Full reverse
const int ESC_NEUTRAL = 1500;  // Stop
const int ESC_MAX = 2000;      // Full forward

// ============ SERVO CONFIGURATION ============
// Adjust these based on your steering geometry
const int SERVO_CENTER = 90;   // Center position (degrees)
const int SERVO_MIN = 45;      // Max left turn
const int SERVO_MAX = 135;     // Max right turn

// ============ SAFETY ============
const unsigned long TIMEOUT_MS = 500;  // Stop if no command for 500ms
const int RAMP_RATE = 5;               // Throttle change per loop (smooth acceleration)

// ============ OBJECTS ============
Servo esc;
Servo steeringServo;

// ============ STATE ============
int targetThrottle = 0;    // Target throttle (-100 to 100)
int currentThrottle = 0;   // Current throttle (ramped)
int targetSteering = 0;    // Target steering (-100 to 100)

unsigned long lastCommandTime = 0;
bool isArmed = false;

// ============ SETUP ============
void setup() {
    // Debug serial (USB)
    Serial.begin(115200);
    Serial.println("Drive & Steering Module Starting...");
    
    // Communication with Raspberry Pi
    Serial1.begin(115200);
    
    // Initialize ESC
    esc.attach(ESC_PIN, ESC_MIN, ESC_MAX);
    esc.writeMicroseconds(ESC_NEUTRAL);
    
    // Initialize steering servo
    steeringServo.attach(SERVO_PIN);
    steeringServo.write(SERVO_CENTER);
    
    // ESC arming sequence (most ESCs require this)
    armESC();
    
    Serial.println("Ready. Waiting for commands...");
    Serial1.println("OK");
}

// ============ ESC ARMING ============
void armESC() {
    Serial.println("Arming ESC...");
    
    // Send neutral signal for 2 seconds
    for (int i = 0; i < 20; i++) {
        esc.writeMicroseconds(ESC_NEUTRAL);
        delay(100);
    }
    
    isArmed = true;
    Serial.println("ESC Armed.");
}

// ============ MAIN LOOP ============
void loop() {
    // Check for incoming commands
    if (Serial1.available()) {
        processCommand();
    }
    
    // Safety timeout - stop if no commands received
    if (millis() - lastCommandTime > TIMEOUT_MS) {
        if (targetThrottle != 0) {
            Serial.println("TIMEOUT - Stopping!");
            targetThrottle = 0;
        }
    }
    
    // Smooth throttle ramping
    rampThrottle();
    
    // Apply outputs
    applyThrottle(currentThrottle);
    applySteering(targetSteering);
    
    delay(20);  // 50Hz control loop
}

// ============ COMMAND PROCESSING ============
void processCommand() {
    static String inputBuffer = "";
    
    while (Serial1.available()) {
        char c = Serial1.read();
        
        if (c == '\n') {
            // Parse complete command
            parseCommand(inputBuffer);
            inputBuffer = "";
        } else if (c != '\r') {
            inputBuffer += c;
            
            // Prevent buffer overflow
            if (inputBuffer.length() > 50) {
                inputBuffer = "";
            }
        }
    }
}

void parseCommand(String cmd) {
    // Expected format: "T<throttle>,S<steering>"
    // Example: "T50,S-20"
    
    int tIndex = cmd.indexOf('T');
    int sIndex = cmd.indexOf('S');
    int commaIndex = cmd.indexOf(',');
    
    if (tIndex == -1 || sIndex == -1 || commaIndex == -1) {
        Serial.println("Invalid command: " + cmd);
        Serial1.println("ERR");
        return;
    }
    
    // Extract throttle value
    String throttleStr = cmd.substring(tIndex + 1, commaIndex);
    targetThrottle = constrain(throttleStr.toInt(), -100, 100);
    
    // Extract steering value
    String steeringStr = cmd.substring(sIndex + 1);
    targetSteering = constrain(steeringStr.toInt(), -100, 100);
    
    lastCommandTime = millis();
    
    // Debug output
    Serial.print("CMD: Throttle=");
    Serial.print(targetThrottle);
    Serial.print("%, Steering=");
    Serial.print(targetSteering);
    Serial.println("%");
    
    // Acknowledge
    Serial1.println("OK");
}

// ============ THROTTLE RAMPING ============
void rampThrottle() {
    // Gradually change current throttle toward target
    // This prevents jerky acceleration
    
    if (currentThrottle < targetThrottle) {
        currentThrottle = min(currentThrottle + RAMP_RATE, targetThrottle);
    } else if (currentThrottle > targetThrottle) {
        currentThrottle = max(currentThrottle - RAMP_RATE, targetThrottle);
    }
}

// ============ OUTPUT FUNCTIONS ============
void applyThrottle(int throttle) {
    // Convert -100...100 to ESC microseconds
    // -100 = full reverse, 0 = neutral, +100 = full forward
    
    if (!isArmed) {
        esc.writeMicroseconds(ESC_NEUTRAL);
        return;
    }
    
    int escValue;
    
    if (throttle == 0) {
        escValue = ESC_NEUTRAL;
    } else if (throttle > 0) {
        // Forward: map 0-100 to 1500-2000
        escValue = map(throttle, 0, 100, ESC_NEUTRAL, ESC_MAX);
    } else {
        // Reverse: map -100-0 to 1000-1500
        escValue = map(throttle, -100, 0, ESC_MIN, ESC_NEUTRAL);
    }
    
    esc.writeMicroseconds(escValue);
}

void applySteering(int steering) {
    // Convert -100...100 to servo angle
    // -100 = full left, 0 = center, +100 = full right
    
    int servoAngle;
    
    if (steering == 0) {
        servoAngle = SERVO_CENTER;
    } else if (steering > 0) {
        // Right turn: map 0-100 to CENTER-MAX
        servoAngle = map(steering, 0, 100, SERVO_CENTER, SERVO_MAX);
    } else {
        // Left turn: map -100-0 to MIN-CENTER
        servoAngle = map(steering, -100, 0, SERVO_MIN, SERVO_CENTER);
    }
    
    steeringServo.write(servoAngle);
}

// ============ EMERGENCY STOP ============
void emergencyStop() {
    targetThrottle = 0;
    currentThrottle = 0;
    targetSteering = 0;
    
    esc.writeMicroseconds(ESC_NEUTRAL);
    steeringServo.write(SERVO_CENTER);
    
    Serial.println("EMERGENCY STOP!");
}

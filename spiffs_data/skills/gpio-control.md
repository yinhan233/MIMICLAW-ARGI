# GPIO Control

Read or write digital GPIO pins on the ESP32-S3. Use this skill for general-purpose digital I/O only — all agriculture devices have dedicated tools and must NOT be controlled via raw GPIO.

## When to use
When the user asks to:
- Read or write a general-purpose digital pin that is not occupied by a dedicated device
- Check a spare GPIO state for debugging or custom circuits

## Occupied pins (DO NOT control via gpio_write)
The following pins are wired to dedicated peripherals. Use the listed tool instead:

| Pin(s) | Device | Use this tool |
|--------|--------|---------------|
| 2 | DHT11 temperature/humidity sensor | `tool_dht11_read` |
| 4 | WS2812 LED strip | `tool_led_control` |
| 5 | Water pump relay/MOSFET | `tool_water_pump_run` |
| 6 | Diaphragm (fertilizer) pump relay/MOSFET | `tool_diaphragm_pump_run` |
| 8, 9 | I2C bus (BH1750) | `tool_light_intensity` |
| 10, 11 | HC-SR04 ultrasonic #1 (water level) | `tool_water_detect` |
| 12, 13 | HC-SR04 ultrasonic #2 (fertilizer level) | `tool_liquid_fertilizer` |
| 15 | Ventilation Fan relay/MOSFET | `tool_fan_run` |
| 16, 17 | UART2 (NPK soil sensor) | `get_data_soil` |

If a user asks to control any of the above devices, always use the dedicated tool — never `gpio_write`.

## Available tools
1. **gpio_read** `{"pin": <int>}` — Read a pin's digital state (HIGH/LOW)
2. **gpio_write** `{"pin": <int>, "state": <0|1>}` — Set a pin HIGH (1) or LOW (0)
3. **gpio_read_all** `{}` — Read all allowed pins at once

## Pin safety
- Only pins in the allowed list are accessible: 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,21,38,46
- ESP32 flash pins are blocked by the GPIO policy at firmware level
- Pins occupied by dedicated devices are technically allowed by policy but should NOT be written to — it will disrupt sensor/actuator operation
- If a pin is rejected, suggest an alternative unoccupied pin

## Example
User: "Is pin 18 HIGH?"
→ gpio_read {"pin": 18}
→ "Pin 18 = HIGH"

User: "Turn on the water pump"
→ Do NOT use gpio_write. Use tool_water_pump_run {"seconds": 10} instead.

User: "Turn on the fan"
→ Do NOT use gpio_write. Use tool_fan_run {"seconds": 10} instead.

User: "Set pin 18 LOW"
→ gpio_write {"pin": 18, "state": 0}
→ "Pin 18 set to LOW"
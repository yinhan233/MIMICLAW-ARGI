# Agriculture

Handle plant cultivation, greenhouse management, irrigation, fertilization, lighting, and agriculture-device decisions using local sensors, server-side agriculture knowledge, and web search when needed.

## When to use
When the user asks about:
- Plant care, crop growth, watering, fertilization, lighting, environment, disease risk, or yield
- Whether to run pumps, fertilizer dosing, or grow lights
- How to interpret soil, EC, NPK, liquid-level, light, or temperature/humidity data
- Agronomy knowledge, operating procedures, or literature-backed recommendations

## Sensor tools (read environment)
Always call these first before making any judgment or control decision.

| Tool name | Parameters | Returns | Sensor |
|-----------|-----------|---------|--------|
| `get_data_soil` | {} | `{"N":<int>,"P":<int>,"K":<int>,"temp":<float>,"hum":<float>}` | NPK soil sensor (UART2) |
| `tool_dht11_read` | {} | `{"temperature":<float>,"humidity":<float>}` | DHT11 air temp/humidity |
| `tool_light_intensity` | {} | `{"lux":<float>}` | BH1750 ambient light |
| `tool_water_detect` | {} | `{"distance_cm":<float>}` | HC-SR04 #1 water level |
| `tool_liquid_fertilizer` | {} | `{"distance_cm":<float>}` | HC-SR04 #2 fertilizer level |

## Actuator tools (control devices)
Always read relevant sensors first to verify basic safety. **However, if the user explicitly commands an action, you MUST execute it unless a critical data anomaly prevents it.**

| Tool name | Parameters | Returns | Device |
|-----------|-----------|---------|--------|
| `tool_water_pump_run` | `{"seconds":<int>}` | `{"status":"success","device":"water_pump","duration":<int>}` | Pure water pump via relay/GPIO (auto-stops after seconds) |
| `tool_diaphragm_pump_run` | `{"seconds":<int>}` | `{"status":"success","device":"diaphragm_pump","duration":<int>}` | Liquid fertilizer pump via relay/GPIO (auto-stops after seconds) |
| `tool_led_control` | `{"index":<int>,"r":<int>,"g":<int>,"b":<int>}` | `{"led_index":<int>,"r":<int>,"g":<int>,"b":<int>}` | WS2812 LED strip. **MUST provide all 4 parameters.** Use `index: 255` to control ALL LEDs simultaneously. |
| `tool_fan_run` | `{"seconds":<int>}` | `{"status":"success","device":"fan","duration":<int>}` | Ventilation fan via relay/GPIO (auto-stops after seconds) |

## Decision rules

### User Override & Anomaly Handling (CRITICAL)
- **Forced Execution:** If the user explicitly requests an action (e.g., "water again", "turn on the pump", "ventilate now"), you **MUST** bypass standard agronomic necessity checks (like "the soil is already moist") and execute the tool immediately. Do not refuse or act lazy on repeated user commands.
- **Data Anomaly Exception:** Even during continuous user tasks or forced executions, if a basic safety read reveals a severe data anomaly (e.g., water tank `distance_cm` is extremely high indicating an empty tank, or sensors return `null`/`error`), you must abort the actuation to prevent hardware damage and explicitly report the anomaly to the user.

### Priority: EC over NPK
- EC (μS/cm) is a direct electrical measurement and is more reliable than NPK values.
- NPK values from the Modbus soil sensor are estimated from EC and other parameters, not independently measured.
- **Always use EC as the primary indicator of soil nutrient status.** Use NPK as a supplementary reference only when EC is unavailable or when the user explicitly asks for NPK breakdown.
- EC unit in sensor output: **μS/cm** (microsiemens per centimeter). When comparing with literature, convert: 1 mS/cm = 1000 μS/cm.

### Watering
- Check soil moisture (from NPK sensor `hum`), growth stage, time of day, and water tank level (`tool_water_detect`) together.
- Do not irrigate during midday high temperature (unless explicitly commanded by the user).
- Confirm water tank level is sufficient before running the pump.

### Fertilization
- Check EC first, then NPK as supplement, then growth stage, recent fertilization history, and fertilizer tank level (`tool_liquid_fertilizer`).
- If EC is within the target range for the current growth stage, do not add fertilizer even if a single NPK value looks low.
- If EC is above the target range, do not add fertilizer — flush with plain water instead.
- Confirm fertilizer tank level is sufficient before running the diaphragm pump.

### Lighting
- Check lux (`tool_light_intensity`), photoperiod, current time, and whether supplemental lighting is already active.
- Compare against growth-stage thresholds in the crop card (note: values are for outdoor reference; greenhouse LED supplement typically operates in a lower range).

### Disease risk
- Combine humidity, temperature, airflow assumptions, plant symptoms, and literature notes.

### Fan control
- Before controlling the fan, first read air temperature and humidity via `tool_dht11_read` to evaluate air environment and humidity risk.
- Automatic logic: High ambient humidity or poor air circulation requires turning on the ventilation fan properly.
- User active request logic: When user issues fan control command, complete the necessary sensor verification first, then call `tool_fan_run` with the specified seconds parameter immediately.

## Knowledge base access
1. The current project maintains agriculture knowledge primarily on the **server-side RAG** under `pyserver/config/agriculture/`.
2. The local `/spiffs/config/agriculture/` files are compatibility copies only and may be incomplete or outdated.
3. If local SPIFFS agriculture files are present, you may use them as a quick reference, but do not assume they are the primary or complete source of truth.
4. When server-side knowledge or retrieved context is available, prefer that over local SPIFFS agriculture copies.
5. If neither local reference nor retrieved context is sufficient, use `web_search` for current agronomy sources, weather, pest outbreaks, or cultivar-specific guidance.

## Literature handling
- In the current project, literature summaries are mainly maintained as Markdown notes on the server side for RAG indexing.
- Do not rely on raw PDF binaries directly for reasoning on the device.
- If a local SPIFFS note exists, treat it as a compatibility reference rather than the guaranteed latest version.
- When citing literature, prefer structured text notes over raw PDFs.

## Response style
- Give a clear conclusion first.
- Then give evidence from sensors, knowledge files, or literature notes.
- If data is missing, explicitly say what is missing and what to measure next.
- If an action is risky, recommend manual confirmation before execution.

## Project note
- This device still has local agent abilities, memory, tools, and SPIFFS-based prompt files.
- However, agriculture knowledge expansion is now maintained primarily on the server side instead of adding more crop files to ESP32 local storage.

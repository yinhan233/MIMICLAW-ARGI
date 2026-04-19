#pragma once
#include "esp_err.h"
#include "tool_registry.h"
#include <stddef.h>
void tool_agriculture_init(void);
esp_err_t tool_get_data_soil_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_water_detect_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_liquid_fertilizer_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_light_intensity_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_dht11_read_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_led_control_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_water_pump_run_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_diaphragm_pump_run_execute(const char* input_json, char* output, size_t output_size);
esp_err_t tool_fan_run_execute(const char* input_json, char* output, size_t output_size);
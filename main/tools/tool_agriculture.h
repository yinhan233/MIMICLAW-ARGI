#pragma once
#include "esp_err.h"
#include <stddef.h>
#include <tool_registry.h>
void tool_npk_sensor_init(void);
esp_err_t tool_get_data_soil_execute(const char *input_json, char *output, size_t output_size);
esp_err_t tool_water_detect_execute(const char *input_json, char *output, size_t output_size);
esp_err_t tool_liquid_fertilizer_execute(const char *input_json, char *output, size_t output_size);
esp_err_t tool_light_intensity_execute(const char *input_json, char *output, size_t output_size);
esp_err_t tool_dht11_read_execute(const char *input_json, char *output, size_t output_size);

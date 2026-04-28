#include "tool_agriculture.h"
#include "bh1750.h"
#include "cJSON.h"
#include "dht11.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "fan_ctrl.h"
#include "hc_sr04.h"
#include "hc_sr04_2.h"
#include "npk_sensor.h"
#include "pump_timer.h"
#include "tool_knowledge.h"
#include "ws2812_led.h"
static i2c_master_bus_handle_t s_i2c_bus_handle;
static const char* TAG = "agriculture";
static bool s_npk_initialized = false;
void tool_agriculture_init(void)
{
    npk_sensor_config_t config = {
        .uart_num = UART_NUM_2,
        .tx_io_num = GPIO_NUM_17,
        .rx_io_num = GPIO_NUM_16,
        .baud_rate = 9600,
        .sensor_addr = 0x01,
        .reg_start_addr = 0x00,
        .reg_count = 7
    };
    if (npk_sensor_init(&config) == ESP_OK) {
        s_npk_initialized = true;
    }
    i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = GPIO_NUM_8,
        .scl_io_num = GPIO_NUM_9,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    i2c_new_master_bus(&bus_cfg, &s_i2c_bus_handle);
    bh1750_init(s_i2c_bus_handle);
    pump_timer_init();
    hc_sr04_init();
    hc_sr04_2_init();
    dht11_init();
    ws2812_led_init();
    fan_init(&fan);
    tool_knowledge_init();
}
esp_err_t tool_get_data_soil_execute(const char* input_json,
    char* output, size_t output_size)
{
    if (!s_npk_initialized) {
        snprintf(output, output_size, "Error: Sensor not initialized");
        return ESP_FAIL;
    }
    npk_sensor_data_t data;
    if (npk_sensor_read(&data) != ESP_OK || !data.valid) {
        snprintf(output, output_size, "Error: Read failed");
        return ESP_FAIL;
    }
    snprintf(output, output_size,
        "{\"N\":%d,\"P\":%d,\"K\":%d,\"temp\":%.1f,\"hum\":%.1f}",
        data.nitrogen, data.phosphorus, data.potassium,
        data.temperature, data.humidity);
    return ESP_OK;
}
esp_err_t tool_water_detect_execute(const char* input_json,
    char* output, size_t output_size)
{
    float distance = hc_sr04_get_distance();
    if (distance < 0) {
        snprintf(output, output_size, "{\"error\":\"timeout\"}");
        return ESP_FAIL;
    }
    snprintf(output, output_size, "{\"distance_cm\":%.2f}", distance);
    return ESP_OK;
}
esp_err_t tool_liquid_fertilizer_execute(const char* input_json,
    char* output, size_t output_size)
{
    float distance = hc_sr04_2_get_distance();
    if (distance < 0) {
        snprintf(output, output_size, "{\"error\":\"timeout\"}");
        return ESP_FAIL;
    }
    snprintf(output, output_size, "{\"distance_cm\":%.2f}", distance);
    return ESP_OK;
}
esp_err_t tool_light_intensity_execute(const char* input_json,
    char* output, size_t output_size)
{
    float lux = bh1750_read_light();
    snprintf(output, output_size, "{\"lux\":%.2f}", lux);
    return ESP_OK;
}
esp_err_t tool_dht11_read_execute(const char* input_json,
    char* output, size_t output_size)
{
    dht11_data_t data;
    for (int retry = 0; retry < 3; retry++) {
        data = dht11_read();
        if (data.success && data.humidity > 1.0f && data.temperature > 1.0f) {
            break;
        }
        if (retry < 2) {
            vTaskDelay(pdMS_TO_TICKS(1500));
        }
    }
    if (!data.success) {
        snprintf(output, output_size, "{\"error\":\"read_failed\"}");
        return ESP_FAIL;
    }
    if (data.humidity <= 1.0f && data.temperature <= 1.0f) {
        snprintf(output, output_size, "{\"error\":\"invalid_data\"}");
        return ESP_FAIL;
    }
    snprintf(output, output_size,
        "{\"temperature\":%.1f,\"humidity\":%.1f}",
        data.temperature, data.humidity);
    return ESP_OK;
}
esp_err_t tool_led_control_execute(const char* input_json,
    char* output, size_t output_size)
{
    cJSON* root = cJSON_Parse(input_json);
    if (!root) {
        snprintf(output, output_size, "{\"error\":\"invalid_json\"}");
        return ESP_FAIL;
    }
    cJSON* index_item = cJSON_GetObjectItem(root, "index");
    cJSON* r_item = cJSON_GetObjectItem(root, "r");
    cJSON* g_item = cJSON_GetObjectItem(root, "g");
    cJSON* b_item = cJSON_GetObjectItem(root, "b");
    if (!r_item || !g_item || !b_item) {
        cJSON_Delete(root);
        snprintf(output, output_size, "{\"error\":\"missing_rgb\"}");
        return ESP_FAIL;
    }
    uint8_t index = (index_item && cJSON_IsNumber(index_item)) ? (uint8_t)index_item->valueint : 255;
    uint8_t r = (uint8_t)r_item->valueint;
    uint8_t g = (uint8_t)g_item->valueint;
    uint8_t b = (uint8_t)b_item->valueint;
    control_ws2812_led(index, r, g, b);
    snprintf(output, output_size, "{\"led_index\":%d,\"r\":%d,\"g\":%d,\"b\":%d}", index, r, g, b);
    cJSON_Delete(root);
    return ESP_OK;
}
esp_err_t tool_water_pump_run_execute(const char* input_json,
    char* output, size_t output_size)
{
    cJSON* root = cJSON_Parse(input_json);
    if (!root) {
        snprintf(output, output_size, "{\"status\":\"error\",\"message\":\"invalid_json\"}");
        return ESP_FAIL;
    }
    cJSON* seconds_item = cJSON_GetObjectItem(root, "seconds");
    if (!seconds_item || !cJSON_IsNumber(seconds_item)) {
        cJSON_Delete(root);
        snprintf(output, output_size, "{\"status\":\"error\",\"message\":\"missing_seconds\"}");
        return ESP_FAIL;
    }
    uint32_t seconds = (uint32_t)seconds_item->valueint;
    if (seconds > 3600) {
        ESP_LOGW("agriculture", "Requested duration %u is too large, capping to 3600s", (unsigned int)seconds);
        seconds = 3600;
    }
    run_water_pump_async(seconds);
    snprintf(output, output_size, "{\"status\":\"success\",\"device\":\"water_pump\",\"duration\":%u}", (unsigned int)seconds);

    cJSON_Delete(root);
    return ESP_OK;
}
esp_err_t tool_diaphragm_pump_run_execute(const char* input_json,
    char* output, size_t output_size)
{
    cJSON* root = cJSON_Parse(input_json);
    if (!root) {
        snprintf(output, output_size, "{\"status\":\"error\",\"message\":\"invalid_json\"}");
        return ESP_FAIL;
    }
    cJSON* seconds_item = cJSON_GetObjectItem(root, "seconds");
    if (!seconds_item || !cJSON_IsNumber(seconds_item)) {
        cJSON_Delete(root);
        snprintf(output, output_size, "{\"status\":\"error\",\"message\":\"missing_seconds\"}");
        return ESP_FAIL;
    }
    uint32_t seconds = (uint32_t)seconds_item->valueint;
    if (seconds > 3600) {
        ESP_LOGW("agriculture", "Requested duration %u is too large, capping to 3600s", (unsigned int)seconds);
        seconds = 3600;
    }
    run_diaphragm_pump_async(seconds);
    snprintf(output, output_size, "{\"status\":\"success\",\"device\":\"diaphragm_pump\",\"duration\":%u}", (unsigned int)seconds);

    cJSON_Delete(root);
    return ESP_OK;
}
esp_err_t tool_fan_run_execute(const char* input_json, char* output, size_t output_size)
{
    cJSON* root = cJSON_Parse(input_json);
    if (!root) {
        snprintf(output, output_size, "{\"status\":\"error\",\"message\":\"invalid_json\"}");
        return ESP_FAIL;
    }

    cJSON* sec_item = cJSON_GetObjectItem(root, "seconds");
    if (!sec_item || !cJSON_IsNumber(sec_item)) {
        cJSON_Delete(root);
        snprintf(output, output_size, "{\"status\":\"error\",\"message\":\"missing_seconds\"}");
        return ESP_FAIL;
    }

    uint32_t seconds = sec_item->valueint;

    start_fan_non_blocking(&fan, seconds);

    snprintf(output, output_size, "{\"status\":\"success\",\"device\":\"fan\",\"duration\":%lu}", seconds);

    cJSON_Delete(root);
    return ESP_OK;
}
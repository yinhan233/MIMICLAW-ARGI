#include "tool_agriculture.h"
#include "bh1750.h"
#include "dht11.h"
#include "esp_log.h"
#include "hc_sr04.h"
#include "hc_sr04_2.h"
#include "npk_sensor.h"
static const char* TAG = "agriculture";
static bool s_npk_initialized = false;
void tool_npk_sensor_init(void)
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
    hc_sr04_init();
    // 超声波2初始化
    hc_sr04_2_init();
    // 光照传感器初始化
    bh1750_init();
    dht11_init();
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
    dht11_data_t data = dht11_read();
    if (!data.success) {
        snprintf(output, output_size, "{\"error\":\"read_failed\"}");
        return ESP_FAIL;
    }
    snprintf(output, output_size,
             "{\"temperature\":%.1f,\"humidity\":%.1f}",
             data.temperature, data.humidity);
    return ESP_OK;
}

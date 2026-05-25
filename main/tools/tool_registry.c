#include "tool_registry.h"
#include "cJSON.h"
#include "esp_log.h"
#include "mimi_config.h"
#include "tools/tool_agriculture.h"
#include "tools/tool_cron.h"
#include "tools/tool_files.h"
#include "tools/tool_get_time.h"
#include "tools/tool_gpio.h"
#include "tools/tool_knowledge_query.h"
#include "tools/tool_web_search.h"
#include <string.h>
static const char* TAG = "tools";

#define MAX_TOOLS 24

static mimi_tool_t s_tools[MAX_TOOLS];
static int s_tool_count = 0;
static char* s_tools_json = NULL; /* cached JSON array string */

static void register_tool(const mimi_tool_t* tool)
{
    if (s_tool_count >= MAX_TOOLS) {
        ESP_LOGE(TAG, "Tool registry full");
        return;
    }
    s_tools[s_tool_count++] = *tool;
    ESP_LOGI(TAG, "Registered tool: %s", tool->name);
}

static void build_tools_json(void)
{
    cJSON* arr = cJSON_CreateArray();

    for (int i = 0; i < s_tool_count; i++) {
        cJSON* tool = cJSON_CreateObject();
        cJSON_AddStringToObject(tool, "name", s_tools[i].name);
        cJSON_AddStringToObject(tool, "description", s_tools[i].description);

        cJSON* schema = cJSON_Parse(s_tools[i].input_schema_json);
        if (schema) {
            cJSON_AddItemToObject(tool, "input_schema", schema);
        }

        cJSON_AddItemToArray(arr, tool);
    }

    free(s_tools_json);
    s_tools_json = cJSON_PrintUnformatted(arr);
    cJSON_Delete(arr);

    ESP_LOGI(TAG, "Tools JSON built (%d tools)", s_tool_count);
}

esp_err_t tool_registry_init(void)
{
    s_tool_count = 0;

    /* Register knowledge_query */
    tool_knowledge_query_init();

    mimi_tool_t kq = {
        .name = "knowledge_query",
        .description = "Query the external agriculture knowledge server for tomato cultivation, fertilization, watering, and greenhouse guidance.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"query\":{\"type\":\"string\",\"description\":\"Knowledge query, e.g. dwarf tomato fertilization\"},"
                             "\"limit\":{\"type\":\"integer\",\"description\":\"Maximum number of knowledge chunks to return\"}},"
                             "\"required\":[\"query\"]}",
        .execute = tool_knowledge_query_execute,
    };
    register_tool(&kq);

    /* Register web_search */
    tool_web_search_init();

    mimi_tool_t ws = {
        .name = "web_search",
        .description = "Search the web for current information via Tavily (preferred) or Brave when configured.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"query\":{\"type\":\"string\",\"description\":\"The search query\"}},"
                             "\"required\":[\"query\"]}",
        .execute = tool_web_search_execute,
    };
    register_tool(&ws);

    /* Register get_current_time */
    mimi_tool_t gt = {
        .name = "get_current_time",
        .description = "Get the current date and time. Also sets the system clock. Call this when you need to know what time or date it is.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_get_time_execute,
    };
    register_tool(&gt);

    /* Register read_file */
    mimi_tool_t rf = {
        .name = "read_file",
        .description = "Read a file from SPIFFS storage. Path must start with " MIMI_SPIFFS_BASE "/.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"path\":{\"type\":\"string\",\"description\":\"Absolute path starting with " MIMI_SPIFFS_BASE "/\"}},"
                             "\"required\":[\"path\"]}",
        .execute = tool_read_file_execute,
    };
    register_tool(&rf);

    /* Register write_file */
    mimi_tool_t wf = {
        .name = "write_file",
        .description = "Write or overwrite a file on SPIFFS storage. Path must start with " MIMI_SPIFFS_BASE "/.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"path\":{\"type\":\"string\",\"description\":\"Absolute path starting with " MIMI_SPIFFS_BASE "/\"},"
                             "\"content\":{\"type\":\"string\",\"description\":\"File content to write\"}},"
                             "\"required\":[\"path\",\"content\"]}",
        .execute = tool_write_file_execute,
    };
    register_tool(&wf);

    /* Register edit_file */
    mimi_tool_t ef = {
        .name = "edit_file",
        .description = "Find and replace text in a file on SPIFFS. Replaces first occurrence of old_string with new_string.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"path\":{\"type\":\"string\",\"description\":\"Absolute path starting with " MIMI_SPIFFS_BASE "/\"},"
                             "\"old_string\":{\"type\":\"string\",\"description\":\"Text to find\"},"
                             "\"new_string\":{\"type\":\"string\",\"description\":\"Replacement text\"}},"
                             "\"required\":[\"path\",\"old_string\",\"new_string\"]}",
        .execute = tool_edit_file_execute,
    };
    register_tool(&ef);

    /* Register list_dir */
    mimi_tool_t ld = {
        .name = "list_dir",
        .description = "List files on SPIFFS storage, optionally filtered by path prefix.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"prefix\":{\"type\":\"string\",\"description\":\"Optional path prefix filter, e.g. " MIMI_SPIFFS_BASE "/memory/\"}},"
                             "\"required\":[]}",
        .execute = tool_list_dir_execute,
    };
    register_tool(&ld);

    /* Register cron_add */
    mimi_tool_t ca = {
        .name = "cron_add",
        .description = "Schedule a recurring or one-shot task. The message will trigger an agent turn when the job fires.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{"
                             "\"name\":{\"type\":\"string\",\"description\":\"Short name for the job\"},"
                             "\"schedule_type\":{\"type\":\"string\",\"description\":\"'every' for recurring interval or 'at' for one-shot at a unix timestamp\"},"
                             "\"interval_s\":{\"type\":\"integer\",\"description\":\"Interval in seconds (required for 'every')\"},"
                             "\"at_epoch\":{\"type\":\"integer\",\"description\":\"Unix timestamp to fire at (required for 'at')\"},"
                             "\"message\":{\"type\":\"string\",\"description\":\"Message to inject when the job fires, triggering an agent turn\"},"
                             "\"channel\":{\"type\":\"string\",\"description\":\"Optional reply channel (e.g. 'telegram'). If omitted, current turn channel is used when available\"},"
                             "\"chat_id\":{\"type\":\"string\",\"description\":\"Optional reply chat_id. Required when channel='telegram'. If omitted during a Telegram turn, current chat_id is used\"}"
                             "},"
                             "\"required\":[\"name\",\"schedule_type\",\"message\"]}",
        .execute = tool_cron_add_execute,
    };
    register_tool(&ca);

    /* Register cron_list */
    mimi_tool_t cl = {
        .name = "cron_list",
        .description = "List all scheduled cron jobs with their status, schedule, and IDs.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_cron_list_execute,
    };
    register_tool(&cl);

    /* Register cron_remove */
    mimi_tool_t cr = {
        .name = "cron_remove",
        .description = "Remove a scheduled cron job by its ID.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"job_id\":{\"type\":\"string\",\"description\":\"The 8-character job ID to remove\"}},"
                             "\"required\":[\"job_id\"]}",
        .execute = tool_cron_remove_execute,
    };
    register_tool(&cr);

    /* Register GPIO tools */
    tool_gpio_init();

    mimi_tool_t gw = {
        .name = "gpio_write",
        .description = "Set a GPIO pin HIGH or LOW. Controls LEDs, relays, and other digital outputs.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"pin\":{\"type\":\"integer\",\"description\":\"GPIO pin number\"},"
                             "\"state\":{\"type\":\"integer\",\"description\":\"1 for HIGH, 0 for LOW\"}},"
                             "\"required\":[\"pin\",\"state\"]}",
        .execute = tool_gpio_write_execute,
    };
    register_tool(&gw);

    mimi_tool_t gr = {
        .name = "gpio_read",
        .description = "Read a GPIO pin state. Returns HIGH or LOW. Use for checking switches, sensors, and digital inputs.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"pin\":{\"type\":\"integer\",\"description\":\"GPIO pin number\"}},"
                             "\"required\":[\"pin\"]}",
        .execute = tool_gpio_read_execute,
    };
    register_tool(&gr);

    mimi_tool_t ga = {
        .name = "gpio_read_all",
        .description = "Read all allowed GPIO pin states in a single call. Returns each pin's HIGH/LOW state.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_gpio_read_all_execute,
    };
    register_tool(&ga);
    // 下面是我们注册的
    mimi_tool_t soil = {
        .name = "get_data_soil",
        .description = "Get real-time soil NPK sensor data.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_get_data_soil_execute,
    };
    register_tool(&soil);
    // 注册水位检测工具
    mimi_tool_t water = {
        .name = "tool_water_detect",
        .description = "Detect water level using ultrasonic sensor #1. Returns distance in cm.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_water_detect_execute,
    };
    register_tool(&water);
    // 注册液肥检测工具
    mimi_tool_t fertilizer = {
        .name = "tool_liquid_fertilizer",
        .description = "Detect liquid fertilizer level using ultrasonic sensor #2. Returns distance in cm.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_liquid_fertilizer_execute,
    };
    register_tool(&fertilizer);
    // 注册光照强度工具
    mimi_tool_t light = {
        .name = "tool_light_intensity",
        .description = "Get ambient light intensity from BH1750 sensor. Returns lux value.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_light_intensity_execute,
    };
    register_tool(&light);
    // 注册温湿度工具
    mimi_tool_t dht11 = {
        .name = "tool_dht11_read",
        .description = "Read temperature and humidity from DHT11 sensor. Returns temperature (°C) and humidity (%).",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{},"
                             "\"required\":[]}",
        .execute = tool_dht11_read_execute,
    };
    register_tool(&dht11);
    // 注册LED工具
    mimi_tool_t led_ctrl = {
        .name = "tool_led_control",
        .description = "Control WS2812 LED strip. Set index (0-15 for single LED, 255 for all), and RGB color values (0-255).",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{"
                             "\"index\":{\"type\":\"integer\",\"description\":\"LED index (0-15), or 255 for all LEDs\"},"
                             "\"r\":{\"type\":\"integer\",\"description\":\"Red value (0-255)\"},"
                             "\"g\":{\"type\":\"integer\",\"description\":\"Green value (0-255)\"},"
                             "\"b\":{\"type\":\"integer\",\"description\":\"Blue value (0-255)\"}},"
                             "\"required\":[\"index\",\"r\",\"g\",\"b\"]}",
        .execute = tool_led_control_execute,
    };
    register_tool(&led_ctrl);
    // 注册水泵工具
    mimi_tool_t water_pump = {
        .name = "tool_water_pump_run",
        .description = "Run water pump (pure water) for specified seconds at 100% speed. The pump will automatically stop after the duration.The pump flow rate is 50 milliliters per second.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"seconds\":{\"type\":\"integer\",\"description\":\"Run duration in seconds\"}},"
                             "\"required\":[\"seconds\"]}",
        .execute = tool_water_pump_run_execute,
    };
    register_tool(&water_pump);
    // 注册液体肥泵控制工具
    mimi_tool_t diaphragm_pump = {
        .name = "tool_diaphragm_pump_run",
        .description = "Run diaphragm pump (liquid fertilizer) for specified seconds at 100% speed. The pump will automatically stop after the duration.The pump flow rate is 50 milliliters per second.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"seconds\":{\"type\":\"integer\",\"description\":\"Run duration in seconds\"}},"
                             "\"required\":[\"seconds\"]}",
        .execute = tool_diaphragm_pump_run_execute,
    };
    register_tool(&diaphragm_pump);
    mimi_tool_t fan_tool = {
        .name = "tool_fan_run",
        .description = "Turn on the ventilation fan for a specific number of seconds.",
        .input_schema_json = "{\"type\":\"object\",\"properties\":{\"seconds\":{\"type\":\"integer\",\"description\":\"Running time in seconds\"}},\"required\":[\"seconds\"]}",
        .execute = tool_fan_run_execute,
    };
    register_tool(&fan_tool);
    /*知识库相关*/
    mimi_tool_t knowledge = {
        .name = "query_knowledge",
        .description = "Query the local agriculture knowledge base for plant cultivation, environment parameters, water/fertilizer management, and crop-specific information. Use this when the user asks about plants, crops, growing conditions, or agricultural practices.",
        .input_schema_json = "{\"type\":\"object\","
                             "\"properties\":{\"query\":{\"type\":\"string\",\"description\":\"The question or topic to search for in the knowledge base\"}},"
                             "\"required\":[\"query\"]}",
        .execute = tool_query_knowledge_execute,
    };
    register_tool(&knowledge);
    build_tools_json();

    ESP_LOGI(TAG, "Tool registry initialized");
    return ESP_OK;
}

const char* tool_registry_get_tools_json(void)
{
    return s_tools_json;
}

esp_err_t tool_registry_execute(const char* name, const char* input_json,
    char* output, size_t output_size)
{
    for (int i = 0; i < s_tool_count; i++) {
        if (strcmp(s_tools[i].name, name) == 0) {
            ESP_LOGI(TAG, "Executing tool: %s", name);
            return s_tools[i].execute(input_json, output, output_size);
        }
    }

    ESP_LOGW(TAG, "Unknown tool: %s", name);
    snprintf(output, output_size, "Error: unknown tool '%s'", name);
    return ESP_ERR_NOT_FOUND;
}

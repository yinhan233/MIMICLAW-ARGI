#include "tool_knowledge.h"
#include "mimi_config.h"
#include "proxy/http_proxy.h"
#include <string.h>
#include <stdlib.h>
#include "esp_log.h"
#include "esp_http_client.h"
#include "esp_heap_caps.h"
#include "cJSON.h"
static const char *TAG = "knowledge";
#ifndef MIMI_KNOWLEDGE_SERVER_URL
#define MIMI_KNOWLEDGE_SERVER_URL "http://192.168.1.100:8000/query"
#endif
#define KNOWLEDGE_BUF_SIZE (8 * 1024)
#define KNOWLEDGE_TIMEOUT_MS 15000
typedef struct {
    char *data;
    size_t len;
    size_t cap;
} knowledge_buf_t;
static esp_err_t http_event_handler(esp_http_client_event_t *evt)
{
    knowledge_buf_t *kb = (knowledge_buf_t *)evt->user_data;
    if (evt->event_id == HTTP_EVENT_ON_DATA) {
        size_t needed = kb->len + evt->data_len;
        if (needed < kb->cap) {
            memcpy(kb->data + kb->len, evt->data, evt->data_len);
            kb->len += evt->data_len;
            kb->data[kb->len] = '\0';
        }
    }
    return ESP_OK;
}
esp_err_t tool_knowledge_init(void)
{
    ESP_LOGI(TAG, "Knowledge tool initialized (server: %s)", MIMI_KNOWLEDGE_SERVER_URL);
    return ESP_OK;
}
esp_err_t tool_query_knowledge_execute(const char *input_json, char *output, size_t output_size)
{
    cJSON *input = cJSON_Parse(input_json);
    if (!input) {
        snprintf(output, output_size, "Error: Invalid input JSON");
        return ESP_ERR_INVALID_ARG;
    }
    cJSON *query_item = cJSON_GetObjectItem(input, "query");
    if (!query_item || !cJSON_IsString(query_item) || query_item->valuestring[0] == '\0') {
        cJSON_Delete(input);
        snprintf(output, output_size, "Error: Missing 'query' field");
        return ESP_ERR_INVALID_ARG;
    }
    ESP_LOGI(TAG, "Querying knowledge base: %s", query_item->valuestring);
    cJSON *req_body = cJSON_CreateObject();
    cJSON_AddStringToObject(req_body, "query", query_item->valuestring);
    cJSON_AddNumberToObject(req_body, "limit", 5);
    char *post_data = cJSON_PrintUnformatted(req_body);
    cJSON_Delete(req_body);
    cJSON_Delete(input);
    if (!post_data) {
        snprintf(output, output_size, "Error: Out of memory");
        return ESP_ERR_NO_MEM;
    }
    knowledge_buf_t kb = {0};
    kb.data = heap_caps_calloc(1, KNOWLEDGE_BUF_SIZE, MALLOC_CAP_SPIRAM);
    if (!kb.data) {
        free(post_data);
        snprintf(output, output_size, "Error: Out of memory");
        return ESP_ERR_NO_MEM;
    }
    kb.cap = KNOWLEDGE_BUF_SIZE;
    esp_http_client_config_t config = {
        .url = MIMI_KNOWLEDGE_SERVER_URL,
        .event_handler = http_event_handler,
        .user_data = &kb,
        .timeout_ms = KNOWLEDGE_TIMEOUT_MS,
        .buffer_size = 4096,
    };
    esp_http_client_handle_t client = esp_http_client_init(&config);
    if (!client) {
        free(post_data);
        free(kb.data);
        snprintf(output, output_size, "Error: HTTP client init failed");
        return ESP_FAIL;
    }
    esp_http_client_set_method(client, HTTP_METHOD_POST);
    esp_http_client_set_header(client, "Content-Type", "application/json");
    esp_http_client_set_post_field(client, post_data, strlen(post_data));
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);
    free(post_data);
    if (err != ESP_OK) {
        free(kb.data);
        snprintf(output, output_size, "Error: Knowledge server request failed");
        return err;
    }
    if (status != 200) {
        ESP_LOGE(TAG, "Knowledge server returned %d", status);
        free(kb.data);
        snprintf(output, output_size, "Error: Knowledge server returned HTTP %d", status);
        return ESP_FAIL;
    }
    cJSON *root = cJSON_Parse(kb.data);
    free(kb.data);
    if (!root) {
        snprintf(output, output_size, "Error: Failed to parse knowledge response");
        return ESP_FAIL;
    }
    cJSON *answer = cJSON_GetObjectItem(root, "answer");
    cJSON *results = cJSON_GetObjectItem(root, "results");
    if (answer && cJSON_IsString(answer) && answer->valuestring[0] != '\0') {
        snprintf(output, output_size, "%s", answer->valuestring);
    } else if (results && cJSON_IsArray(results) && cJSON_GetArraySize(results) > 0) {
        size_t off = 0;
        int idx = 0;
        cJSON *item;
        cJSON_ArrayForEach(item, results) {
            if (idx >= 5) break;
            if (off >= output_size - 1) break;
            cJSON *snippet = cJSON_GetObjectItem(item, "snippet");
            cJSON *source = cJSON_GetObjectItem(item, "source");
            cJSON *heading = cJSON_GetObjectItem(item, "heading");
            int written = snprintf(output + off, output_size - off,
                                   "[%d] %s\n%s\n(来源: %s)\n\n",
                                   idx + 1,
                                   (heading && cJSON_IsString(heading)) ? heading->valuestring : "",
                                   (snippet && cJSON_IsString(snippet)) ? snippet->valuestring : "",
                                   (source && cJSON_IsString(source)) ? source->valuestring : "");
            if (written < 0) break;
            if ((size_t)written >= output_size - off) {
                off = output_size - 1;
                break;
            }
            off += (size_t)written;
            idx++;
        }
        if (off == 0) {
            snprintf(output, output_size, "No relevant knowledge found in local database.");
        }
    } else {
        snprintf(output, output_size, "No relevant knowledge found in local database.");
    }
    cJSON_Delete(root);
    ESP_LOGI(TAG, "Knowledge query complete, %d bytes result", (int)strlen(output));
    return ESP_OK;
}

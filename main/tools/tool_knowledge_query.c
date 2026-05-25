#include "tool_knowledge_query.h"
#include "mimi_config.h"
#include "proxy/http_proxy.h"

#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "esp_crt_bundle.h"
#include "esp_heap_caps.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "nvs.h"

static const char *TAG = "knowledge_query";

#define KNOWLEDGE_BUF_SIZE (16 * 1024)
#define KNOWLEDGE_DEFAULT_LIMIT 5
#define KNOWLEDGE_MAX_LIMIT 10

typedef struct {
    char *data;
    size_t len;
    size_t cap;
} knowledge_buf_t;

static char s_server_url[256] = {0};
static char s_api_token[128] = {0};

static esp_err_t http_event_handler(esp_http_client_event_t *evt)
{
    knowledge_buf_t *kb = (knowledge_buf_t *)evt->user_data;
    if (!kb || evt->event_id != HTTP_EVENT_ON_DATA) {
        return ESP_OK;
    }

    size_t needed = kb->len + evt->data_len;
    if (needed >= kb->cap) {
        size_t copy_len = (kb->cap > kb->len + 1) ? (kb->cap - kb->len - 1) : 0;
        if (copy_len > 0) {
            memcpy(kb->data + kb->len, evt->data, copy_len);
            kb->len += copy_len;
            kb->data[kb->len] = '\0';
        }
        return ESP_OK;
    }

    memcpy(kb->data + kb->len, evt->data, evt->data_len);
    kb->len += evt->data_len;
    kb->data[kb->len] = '\0';
    return ESP_OK;
}

static int clamp_limit(int limit)
{
    if (limit <= 0) {
        return KNOWLEDGE_DEFAULT_LIMIT;
    }
    if (limit > KNOWLEDGE_MAX_LIMIT) {
        return KNOWLEDGE_MAX_LIMIT;
    }
    return limit;
}

static void safe_copy(char *dst, size_t dst_size, const char *src)
{
    if (!dst || dst_size == 0) {
        return;
    }
    if (!src) {
        dst[0] = '\0';
        return;
    }

    size_t n = strnlen(src, dst_size - 1);
    memcpy(dst, src, n);
    dst[n] = '\0';
}

static char *build_payload(const char *query, int limit)
{
    cJSON *root = cJSON_CreateObject();
    if (!root) {
        return NULL;
    }

    cJSON_AddStringToObject(root, "query", query);
    cJSON_AddNumberToObject(root, "limit", limit);
    cJSON_AddNumberToObject(root, "top_k", limit);

    char *payload = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    return payload;
}

static void format_result_items(cJSON *items, char *output, size_t output_size)
{
    size_t off = 0;
    int idx = 0;
    cJSON *item = NULL;

    cJSON_ArrayForEach(item, items) {
        if (idx >= KNOWLEDGE_MAX_LIMIT || off >= output_size - 1) {
            break;
        }

        cJSON *title = cJSON_GetObjectItem(item, "title");
        cJSON *snippet = cJSON_GetObjectItem(item, "snippet");
        cJSON *source = cJSON_GetObjectItem(item, "source");
        cJSON *content = cJSON_GetObjectItem(item, "content");

        const char *title_s = (title && cJSON_IsString(title)) ? title->valuestring : "(untitled)";
        const char *source_s = (source && cJSON_IsString(source)) ? source->valuestring : "";
        const char *body_s = "";

        if (snippet && cJSON_IsString(snippet) && snippet->valuestring[0] != '\0') {
            body_s = snippet->valuestring;
        } else if (content && cJSON_IsString(content)) {
            body_s = content->valuestring;
        }

        int written = snprintf(output + off, output_size - off,
                               "%d. %s\n   source: %s\n   %s\n\n",
                               idx + 1, title_s, source_s, body_s);
        if (written < 0) {
            break;
        }
        if ((size_t)written >= output_size - off) {
            off = output_size - 1;
            break;
        }
        off += (size_t)written;
        idx++;
    }

    if (idx == 0) {
        snprintf(output, output_size, "Knowledge server returned no usable results.");
    }
}

static void format_knowledge_response(const char *raw_json, char *output, size_t output_size)
{
    cJSON *root = cJSON_Parse(raw_json);
    if (!root) {
        snprintf(output, output_size, "Error: Failed to parse knowledge server response");
        return;
    }

    cJSON *items = cJSON_GetObjectItem(root, "results");
    if ((!items || !cJSON_IsArray(items))) {
        cJSON *data = cJSON_GetObjectItem(root, "data");
        if (data && cJSON_IsObject(data)) {
            items = cJSON_GetObjectItem(data, "results");
        } else {
            items = data;
        }
    }

    if (items && cJSON_IsArray(items) && cJSON_GetArraySize(items) > 0) {
        format_result_items(items, output, output_size);
        cJSON_Delete(root);
        return;
    }

    cJSON *answer = cJSON_GetObjectItem(root, "answer");
    if (answer && cJSON_IsString(answer) && answer->valuestring[0] != '\0') {
        snprintf(output, output_size, "%s", answer->valuestring);
        cJSON_Delete(root);
        return;
    }

    char *printed = cJSON_PrintUnformatted(root);
    if (printed) {
        snprintf(output, output_size, "%s", printed);
        free(printed);
    } else {
        snprintf(output, output_size, "Knowledge server returned an empty response.");
    }

    cJSON_Delete(root);
}

esp_err_t tool_knowledge_query_init(void)
{
    safe_copy(s_server_url, sizeof(s_server_url), MIMI_SECRET_KNOWLEDGE_URL);
    safe_copy(s_api_token, sizeof(s_api_token), MIMI_SECRET_KNOWLEDGE_TOKEN);

    nvs_handle_t nvs;
    if (nvs_open(MIMI_NVS_SEARCH, NVS_READONLY, &nvs) == ESP_OK) {
        char tmp[256] = {0};
        size_t len = sizeof(tmp);
        if (nvs_get_str(nvs, MIMI_NVS_KEY_KNOWLEDGE_URL, tmp, &len) == ESP_OK && tmp[0]) {
            safe_copy(s_server_url, sizeof(s_server_url), tmp);
        }

        memset(tmp, 0, sizeof(tmp));
        len = sizeof(tmp);
        if (nvs_get_str(nvs, MIMI_NVS_KEY_KNOWLEDGE_TOKEN, tmp, &len) == ESP_OK && tmp[0]) {
            safe_copy(s_api_token, sizeof(s_api_token), tmp);
        }
        nvs_close(nvs);
    }

    if (s_server_url[0] != '\0') {
        ESP_LOGI(TAG, "Knowledge query initialized: %s", s_server_url);
    } else {
        ESP_LOGW(TAG, "Knowledge server URL not configured");
    }
    return ESP_OK;
}

esp_err_t tool_knowledge_query_execute(const char *input_json, char *output, size_t output_size)
{
    if (!output || output_size == 0) {
        return ESP_ERR_INVALID_ARG;
    }

    if (s_server_url[0] == '\0') {
        snprintf(output, output_size,
                 "Error: Knowledge server is not configured. Set MIMI_SECRET_KNOWLEDGE_URL in main/mimi_secrets.h. See docs/KNOWLEDGE_SERVER_API.md");
        return ESP_ERR_INVALID_STATE;
    }

    cJSON *input = cJSON_Parse(input_json);
    if (!input) {
        snprintf(output, output_size, "Error: Invalid input JSON");
        return ESP_ERR_INVALID_ARG;
    }

    cJSON *query = cJSON_GetObjectItem(input, "query");
    cJSON *limit = cJSON_GetObjectItem(input, "limit");
    if (!query || !cJSON_IsString(query) || query->valuestring[0] == '\0') {
        cJSON_Delete(input);
        snprintf(output, output_size, "Error: Missing 'query' field");
        return ESP_ERR_INVALID_ARG;
    }

    int limit_value = clamp_limit(cJSON_IsNumber(limit) ? limit->valueint : KNOWLEDGE_DEFAULT_LIMIT);
    char query_copy[256];
    safe_copy(query_copy, sizeof(query_copy), query->valuestring);
    char *payload = build_payload(query_copy, limit_value);
    cJSON_Delete(input);
    if (!payload) {
        snprintf(output, output_size, "Error: Out of memory");
        return ESP_ERR_NO_MEM;
    }

    knowledge_buf_t kb = {0};
    kb.data = heap_caps_calloc(1, KNOWLEDGE_BUF_SIZE, MALLOC_CAP_SPIRAM);
    kb.cap = KNOWLEDGE_BUF_SIZE;
    if (!kb.data) {
        free(payload);
        snprintf(output, output_size, "Error: Out of memory");
        return ESP_ERR_NO_MEM;
    }

    esp_http_client_config_t config = {
        .url = s_server_url,
        .event_handler = http_event_handler,
        .user_data = &kb,
        .timeout_ms = 20000,
        .buffer_size = 4096,
        .buffer_size_tx = 4096,
        .crt_bundle_attach = esp_crt_bundle_attach,
    };

    esp_http_client_handle_t client = esp_http_client_init(&config);
    if (!client) {
        free(payload);
        free(kb.data);
        snprintf(output, output_size, "Error: Failed to initialize HTTP client");
        return ESP_FAIL;
    }

    esp_http_client_set_method(client, HTTP_METHOD_POST);
    esp_http_client_set_header(client, "Content-Type", "application/json");
    esp_http_client_set_header(client, "Accept", "application/json");
    if (s_api_token[0] != '\0') {
        char auth[160];
        snprintf(auth, sizeof(auth), "Bearer %s", s_api_token);
        esp_http_client_set_header(client, "Authorization", auth);
    }
    esp_http_client_set_post_field(client, payload, strlen(payload));

    ESP_LOGI(TAG, "Querying knowledge server for: %s", query_copy);
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);
    free(payload);

    if (err != ESP_OK) {
        free(kb.data);
        snprintf(output, output_size, "Error: Knowledge query request failed");
        return err;
    }

    if (status < 200 || status >= 300) {
        ESP_LOGE(TAG, "Knowledge server returned HTTP %d", status);
        snprintf(output, output_size, "Error: Knowledge server returned HTTP %d", status);
        free(kb.data);
        return ESP_FAIL;
    }

    format_knowledge_response(kb.data, output, output_size);
    free(kb.data);
    ESP_LOGI(TAG, "Knowledge query complete, %d bytes result", (int)strlen(output));
    return ESP_OK;
}

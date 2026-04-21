#pragma once

#include "esp_err.h"
#include <stddef.h>

/**
 * Initialize knowledge query tool configuration.
 */
esp_err_t tool_knowledge_query_init(void);

/**
 * Query the external knowledge server with JSON input:
 * {"query":"...", "limit":5}
 */
esp_err_t tool_knowledge_query_execute(const char *input_json, char *output, size_t output_size);

#pragma once
#include "esp_err.h"
#include <stddef.h>
esp_err_t tool_knowledge_init(void);
esp_err_t tool_query_knowledge_execute(const char* input_json, char* output, size_t output_size);

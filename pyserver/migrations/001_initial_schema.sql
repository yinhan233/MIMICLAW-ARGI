-- AgriAgent Platform - PostgreSQL Schema
-- 对应架构设计文档中定义的 23 张核心数据表

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ============================================================
-- 用户与认证
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username    VARCHAR(64) NOT NULL UNIQUE,
    email       VARCHAR(128) NOT NULL UNIQUE,
    phone       VARCHAR(32),
    password_hash VARCHAR(255) NOT NULL,
    status      VARCHAR(16) NOT NULL DEFAULT 'active',
    role        VARCHAR(16) NOT NULL DEFAULT 'user',
    display_name VARCHAR(64),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_status ON users(status);


CREATE TABLE IF NOT EXISTS user_sessions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_token_hash  VARCHAR(255),
    ip                  VARCHAR(64),
    user_agent          TEXT,
    expires_at          TIMESTAMPTZ NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at          TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON user_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON user_sessions(expires_at);


CREATE TABLE IF NOT EXISTS user_llm_credentials (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name              VARCHAR(64) NOT NULL,
    provider          VARCHAR(32) NOT NULL DEFAULT 'openai_compatible',
    base_url          VARCHAR(255) NOT NULL DEFAULT 'https://api.deepseek.com/chat/completions',
    api_key_encrypted TEXT NOT NULL,
    model             VARCHAR(64) NOT NULL DEFAULT 'deepseek-v4-flash',
    is_default        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_llm_creds_user_id ON user_llm_credentials(user_id);
CREATE INDEX IF NOT EXISTS idx_llm_creds_is_default ON user_llm_credentials(user_id, is_default);


-- ============================================================
-- 设备
-- ============================================================

CREATE TABLE IF NOT EXISTS devices (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_code       VARCHAR(32) NOT NULL UNIQUE,
    mac_address       VARCHAR(17) NOT NULL UNIQUE,
    serial_no         VARCHAR(64),
    device_token_hash VARCHAR(255),
    claim_status      VARCHAR(16) NOT NULL DEFAULT 'unclaimed',
    name              VARCHAR(64) NOT NULL DEFAULT '未命名设备',
    model             VARCHAR(64),
    firmware_version  VARCHAR(32),
    hardware_version  VARCHAR(32),
    capabilities      JSONB DEFAULT '[]'::jsonb,
    online_status     VARCHAR(16) NOT NULL DEFAULT 'offline',
    last_seen_at     TIMESTAMPTZ,
    registered_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_devices_code ON devices(device_code);
CREATE INDEX IF NOT EXISTS idx_devices_mac ON devices(mac_address);
CREATE INDEX IF NOT EXISTS idx_devices_claim ON devices(claim_status);
CREATE INDEX IF NOT EXISTS idx_devices_online ON devices(online_status);


CREATE TABLE IF NOT EXISTS device_bindings (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id     UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    binding_name  VARCHAR(64),
    binding_role  VARCHAR(16) NOT NULL DEFAULT 'owner',
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    bound_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    unbound_at    TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_bindings_device ON device_bindings(device_id);
CREATE INDEX IF NOT EXISTS idx_bindings_user ON device_bindings(user_id);
CREATE INDEX IF NOT EXISTS idx_bindings_active ON device_bindings(user_id, is_active);


CREATE TABLE IF NOT EXISTS device_groups (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        VARCHAR(64) NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_groups_user ON device_groups(user_id);


CREATE TABLE IF NOT EXISTS device_group_members (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id    UUID NOT NULL REFERENCES device_groups(id) ON DELETE CASCADE,
    device_id   UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_group_members_unique ON device_group_members(group_id, device_id);


-- ============================================================
-- 作物知识
-- ============================================================

CREATE TABLE IF NOT EXISTS crop_species (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code        VARCHAR(32) NOT NULL UNIQUE,
    name_zh     VARCHAR(64) NOT NULL,
    name_en     VARCHAR(64),
    category    VARCHAR(32),
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_crop_code ON crop_species(code);


CREATE TABLE IF NOT EXISTS crop_profiles (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    crop_species_id   UUID NOT NULL REFERENCES crop_species(id) ON DELETE CASCADE,
    stage_code        VARCHAR(32) NOT NULL,
    profile_name      VARCHAR(64) NOT NULL,
    light_min_lux     NUMERIC(10, 2),
    light_max_lux     NUMERIC(10, 2),
    temp_min_c        NUMERIC(5, 2),
    temp_max_c        NUMERIC(5, 2),
    humidity_min_pct  NUMERIC(5, 2),
    humidity_max_pct  NUMERIC(5, 2),
    soil_moisture_min NUMERIC(10, 2),
    soil_moisture_max NUMERIC(10, 2),
    ec_min            NUMERIC(10, 2),
    ec_max            NUMERIC(10, 2),
    ph_min            NUMERIC(5, 2),
    ph_max            NUMERIC(5, 2),
    source_type       VARCHAR(16) NOT NULL DEFAULT 'default',
    created_by        UUID,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_crop_profiles_species ON crop_profiles(crop_species_id);
CREATE INDEX IF NOT EXISTS idx_crop_profiles_stage ON crop_profiles(crop_species_id, stage_code);


-- ============================================================
-- 设备配置
-- ============================================================

CREATE TABLE IF NOT EXISTS device_profiles (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id               UUID NOT NULL UNIQUE REFERENCES devices(id) ON DELETE CASCADE,
    crop_species_id         UUID REFERENCES crop_species(id),
    nickname                VARCHAR(64),
    location_text           VARCHAR(128),
    auto_light_enabled      BOOLEAN NOT NULL DEFAULT TRUE,
    auto_irrigation_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    auto_fertilization_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    safety_lock             BOOLEAN NOT NULL DEFAULT TRUE,
    override_json           JSONB,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dev_profiles_device ON device_profiles(device_id);
CREATE INDEX IF NOT EXISTS idx_dev_profiles_crop ON device_profiles(crop_species_id);


CREATE TABLE IF NOT EXISTS device_llm_overrides (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id       UUID NOT NULL UNIQUE REFERENCES devices(id) ON DELETE CASCADE,
    credential_id   UUID REFERENCES user_llm_credentials(id),
    prompt_preset   VARCHAR(64),
    temperature     NUMERIC(4, 2),
    max_tokens      INTEGER,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ============================================================
-- 知识库
-- ============================================================

CREATE TABLE IF NOT EXISTS knowledge_documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    crop_species_id UUID REFERENCES crop_species(id),
    title           VARCHAR(255) NOT NULL,
    source_path     VARCHAR(255),
    source_url      VARCHAR(512),
    doc_type        VARCHAR(32) NOT NULL DEFAULT 'manual',
    language        VARCHAR(16) NOT NULL DEFAULT 'zh',
    version         VARCHAR(32),
    metadata_json   JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kb_docs_crop ON knowledge_documents(crop_species_id);
CREATE INDEX IF NOT EXISTS idx_kb_docs_type ON knowledge_documents(doc_type);


CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    chunk_no        VARCHAR(16) NOT NULL,
    heading         VARCHAR(255),
    content         TEXT NOT NULL,
    normalized_text TEXT,
    metadata_json   JSONB,
    vector_ref      VARCHAR(128),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kb_chunks_doc ON knowledge_chunks(document_id, chunk_no);


-- ============================================================
-- 遥测与事件
-- ============================================================

CREATE TABLE IF NOT EXISTS telemetry_logs (
    id                    BIGSERIAL PRIMARY KEY,
    device_id             UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    ts                    TIMESTAMPTZ NOT NULL,
    metric_type           VARCHAR(32) NOT NULL DEFAULT 'environment',
    lux                   NUMERIC(10, 2),
    temperature_c         NUMERIC(5, 2),
    humidity_pct          NUMERIC(5, 2),
    soil_temp_c           NUMERIC(5, 2),
    soil_moisture_pct     NUMERIC(10, 2),
    ec_us_cm              NUMERIC(10, 2),
    ph                    NUMERIC(5, 2),
    nitrogen_mgkg         NUMERIC(10, 2),
    phosphorus_mgkg       NUMERIC(10, 2),
    potassium_mgkg        NUMERIC(10, 2),
    water_level_cm        NUMERIC(10, 2),
    fertilizer_level_cm   NUMERIC(10, 2),
    raw_payload           JSONB,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_telemetry_device ON telemetry_logs(device_id);
CREATE INDEX IF NOT EXISTS idx_telemetry_ts ON telemetry_logs(device_id, ts DESC);


CREATE TABLE IF NOT EXISTS device_events (
    id          BIGSERIAL PRIMARY KEY,
    device_id   UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    event_type  VARCHAR(32) NOT NULL,
    severity    VARCHAR(16) NOT NULL DEFAULT 'info',
    message     TEXT NOT NULL,
    payload     JSONB,
    ts          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_events_device ON device_events(device_id, ts DESC);


-- ============================================================
-- 对话与推理
-- ============================================================

CREATE TABLE IF NOT EXISTS conversations (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id   UUID REFERENCES devices(id),
    user_id     UUID REFERENCES users(id),
    channel     VARCHAR(16) NOT NULL DEFAULT 'web',
    title       VARCHAR(128),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_convs_device ON conversations(device_id);
CREATE INDEX IF NOT EXISTS idx_convs_user ON conversations(user_id);


CREATE TABLE IF NOT EXISTS conversation_messages (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id  UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_type      VARCHAR(16) NOT NULL,
    sender_id        UUID,
    content          TEXT NOT NULL,
    tool_calls_json  JSONB,
    token_usage_json JSONB,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conv_msgs_conv ON conversation_messages(conversation_id, created_at);


CREATE TABLE IF NOT EXISTS agent_runs (
    id                          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id                   UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    telemetry_log_id            BIGINT REFERENCES telemetry_logs(id),
    conversation_id             UUID REFERENCES conversations(id),
    trigger_type                VARCHAR(32) NOT NULL,
    input_summary               TEXT NOT NULL,
    rag_context_summary         TEXT,
    decision                    VARCHAR(64),
    decision_reason             TEXT,
    recommended_command_type    VARCHAR(32),
    recommended_payload         JSONB,
    status                      VARCHAR(16) NOT NULL DEFAULT 'success',
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_runs_device ON agent_runs(device_id, created_at DESC);


-- ============================================================
-- 命令
-- ============================================================

CREATE TABLE IF NOT EXISTS commands (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id      UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    agent_run_id   UUID REFERENCES agent_runs(id),
    command_type   VARCHAR(32) NOT NULL,
    payload        JSONB NOT NULL,
    priority       SMALLINT NOT NULL DEFAULT 0,
    status         VARCHAR(16) NOT NULL DEFAULT 'pending',
    source         VARCHAR(32) NOT NULL DEFAULT 'agent',
    dedupe_key     VARCHAR(128),
    issued_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at     TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_commands_device ON commands(device_id, status, issued_at DESC);
CREATE INDEX IF NOT EXISTS idx_commands_dedupe ON commands(dedupe_key) WHERE dedupe_key IS NOT NULL;


CREATE TABLE IF NOT EXISTS command_results (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    command_id      UUID NOT NULL UNIQUE REFERENCES commands(id) ON DELETE CASCADE,
    device_id       UUID NOT NULL REFERENCES devices(id),
    ack_status      VARCHAR(16) NOT NULL DEFAULT 'accepted',
    result_payload  JSONB,
    error_code      VARCHAR(64),
    error_message   TEXT,
    acked_at        TIMESTAMPTZ
);


-- ============================================================
-- 批量任务
-- ============================================================

CREATE TABLE IF NOT EXISTS batch_tasks (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id),
    task_type   VARCHAR(32) NOT NULL,
    target_scope VARCHAR(16) NOT NULL,
    payload     JSONB NOT NULL,
    status      VARCHAR(16) NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_batch_tasks_user ON batch_tasks(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_batch_tasks_status ON batch_tasks(status);


CREATE TABLE IF NOT EXISTS batch_task_targets (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    batch_task_id UUID NOT NULL REFERENCES batch_tasks(id) ON DELETE CASCADE,
    device_id     UUID NOT NULL REFERENCES devices(id),
    status        VARCHAR(16) NOT NULL DEFAULT 'pending',
    result_json   JSONB,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_batch_targets_task ON batch_task_targets(batch_task_id);


-- ============================================================
-- 审计日志
-- ============================================================

CREATE TABLE IF NOT EXISTS audit_logs (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_type    VARCHAR(16) NOT NULL,
    actor_id      UUID,
    action        VARCHAR(64) NOT NULL,
    resource_type VARCHAR(32),
    resource_id   VARCHAR(64),
    detail_json   JSONB,
    ip            VARCHAR(64),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_logs(actor_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);


-- ============================================================
-- 种子数据：基础作物
-- ============================================================

INSERT INTO crop_species (code, name_zh, name_en, category, description)
VALUES
    ('tomato',   '番茄',   'Tomato',      '茄果类',  '番茄是茄科番茄属一年生或多年生草本植物。')
ON CONFLICT (code) DO NOTHING;

INSERT INTO crop_species (code, name_zh, name_en, category)
VALUES
    ('lettuce',  '生菜',   'Lettuce',      '叶菜类'),
    ('pepper',  '辣椒',   'Pepper',       '茄果类'),
    ('cucumber','黄瓜',   'Cucumber',     '瓜类'),
    ('strawberry','草莓', 'Strawberry',   '浆果类')
ON CONFLICT (code) DO NOTHING;


-- ============================================================
-- 种子数据：番茄各阶段默认配置
-- ============================================================

INSERT INTO crop_profiles (crop_species_id, stage_code, profile_name, light_min_lux, light_max_lux, temp_min_c, temp_max_c, humidity_min_pct, humidity_max_pct, soil_moisture_min, soil_moisture_max, source_type)
SELECT id, 'seedling', '番茄-苗期', 15000, 40000, 18, 28, 60, 80, 65, 80, 'default' FROM crop_species WHERE code = 'tomato'
ON CONFLICT DO NOTHING;

INSERT INTO crop_profiles (crop_species_id, stage_code, profile_name, light_min_lux, light_max_lux, temp_min_c, temp_max_c, humidity_min_pct, humidity_max_pct, soil_moisture_min, soil_moisture_max, source_type)
SELECT id, 'vegetative', '番茄-营养生长期', 25000, 50000, 20, 30, 55, 75, 60, 75, 'default' FROM crop_species WHERE code = 'tomato'
ON CONFLICT DO NOTHING;

INSERT INTO crop_profiles (crop_species_id, stage_code, profile_name, light_min_lux, light_max_lux, temp_min_c, temp_max_c, humidity_min_pct, humidity_max_pct, soil_moisture_min, soil_moisture_max, source_type)
SELECT id, 'flowering', '番茄-开花期', 30000, 60000, 22, 32, 50, 70, 55, 70, 'default' FROM crop_species WHERE code = 'tomato'
ON CONFLICT DO NOTHING;

INSERT INTO crop_profiles (crop_species_id, stage_code, profile_name, light_min_lux, light_max_lux, temp_min_c, temp_max_c, humidity_min_pct, humidity_max_pct, soil_moisture_min, soil_moisture_max, ec_min, ec_max, source_type)
SELECT id, 'fruiting', '番茄-结果期', 35000, 70000, 22, 33, 50, 70, 55, 70, 1.5, 3.5, 'default' FROM crop_species WHERE code = 'tomato'
ON CONFLICT DO NOTHING;

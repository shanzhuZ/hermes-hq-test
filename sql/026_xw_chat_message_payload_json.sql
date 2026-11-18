-- 前端下任务传入的原始请求 JSON（渲染提问用），对齐 hermes-xa hermes_user_dialogues.payload_json
USE `hermes-hq-test`;

ALTER TABLE xw_chat_message
  ADD COLUMN payload_json JSON NULL COMMENT '前端传入的原始请求 JSON（原样存储，渲染提问用）' AFTER content;

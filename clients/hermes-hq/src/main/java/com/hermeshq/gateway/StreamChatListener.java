package com.hermeshq.gateway;

/**
 * Gateway chat/stream SSE 回调（问答透传用）。
 */
public interface StreamChatListener {

    /**
     * 收到 Gateway 事件。
     *
     * @param eventName SSE event 名（如 assistant.delta / run.completed / done）
     * @param dataJson  data 行原始 JSON 字符串
     */
    void onEvent(String eventName, String dataJson);

    /**
     * 是否应中断读流（如用户取消）。
     */
    boolean shouldAbort();
}

package com.hermeshq.qa.mapper;

import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

/**
 * 问答多轮表 xw_qa_turn。
 */
public interface XwQaTurnMapper {

    int insertTurn(@Param("sessionId") String sessionId,
                   @Param("taskId") String taskId,
                   @Param("question") String question,
                   @Param("status") String status);

    int markRunning(@Param("taskId") String taskId);

    int markDone(@Param("taskId") String taskId, @Param("answer") String answer);

    int markFailed(@Param("taskId") String taskId, @Param("answer") String answer);

    int markCancelled(@Param("taskId") String taskId, @Param("answer") String answer);

    Map<String, Object> selectByTaskId(@Param("taskId") String taskId);

    List<Map<String, Object>> selectBySessionId(@Param("sessionId") String sessionId);

    /** 同会话是否有进行中的一轮（pending/running）。 */
    Map<String, Object> selectActiveBySessionId(@Param("sessionId") String sessionId);
}

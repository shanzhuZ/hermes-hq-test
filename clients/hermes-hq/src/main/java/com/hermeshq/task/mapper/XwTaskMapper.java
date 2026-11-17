package com.hermeshq.task.mapper;

import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

/**
 * 对接 hermes-hq-test 库：xw_chat_session / xw_chat_task / xw_task_phase / xw_chat_message。
 */
public interface XwTaskMapper {

    int insertSession(@Param("sessionId") String sessionId,
                      @Param("hermesSessionId") String hermesSessionId,
                      @Param("title") String title);

    int insertTask(@Param("taskId") String taskId,
                   @Param("sessionId") String sessionId,
                   @Param("skillName") String skillName,
                   @Param("userMessage") String userMessage);

    int insertUserMessage(@Param("sessionId") String sessionId,
                          @Param("taskId") String taskId,
                          @Param("content") String content);

    Map<String, Object> selectTaskById(@Param("taskId") String taskId);

    Map<String, Object> selectSessionById(@Param("sessionId") String sessionId);

    Map<String, Object> selectActiveTaskByHermesSession(@Param("hermesSessionId") String hermesSessionId);

    int markTaskFailed(@Param("taskId") String taskId, @Param("errorMessage") String errorMessage);

    int markTaskCancelled(@Param("taskId") String taskId, @Param("errorMessage") String errorMessage);

    int skipOpenPhases(@Param("taskId") String taskId);

    int insertCancelledMessage(@Param("sessionId") String sessionId,
                               @Param("taskId") String taskId,
                               @Param("content") String content);

    List<Map<String, Object>> selectPhasesByTaskId(@Param("taskId") String taskId);

    int countHistoryTasks(@Param("skillName") String skillName, @Param("status") String status);

    List<Map<String, Object>> selectHistoryTasks(@Param("skillName") String skillName,
                                                 @Param("status") String status,
                                                 @Param("offset") int offset,
                                                 @Param("limit") int limit);
}

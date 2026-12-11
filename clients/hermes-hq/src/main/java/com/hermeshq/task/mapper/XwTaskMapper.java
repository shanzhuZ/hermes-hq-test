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
                   @Param("userId") String userId,
                   @Param("skillName") String skillName,
                   @Param("userMessage") String userMessage,
                   @Param("personName") String personName);

    int updateTaskPersonName(@Param("taskId") String taskId,
                             @Param("personName") String personName);

    int insertUserMessage(@Param("sessionId") String sessionId,
                          @Param("taskId") String taskId,
                          @Param("content") String content,
                          @Param("payloadJson") String payloadJson);

    /** 任务首条用户提问（含 payload_json，历史/节点渲染用）。 */
    Map<String, Object> selectUserInput(@Param("taskId") String taskId);

    Map<String, Object> selectTaskById(@Param("taskId") String taskId);

    /** 按 taskId 列表批量查任务（Excel 批次 status 轮询）。 */
    List<Map<String, Object>> selectTasksByIds(@Param("taskIds") List<String> taskIds);

    Map<String, Object> selectSessionById(@Param("sessionId") String sessionId);

    Map<String, Object> selectActiveTaskByHermesSession(@Param("hermesSessionId") String hermesSessionId);

    int markTaskFailed(@Param("taskId") String taskId, @Param("errorMessage") String errorMessage);

    int markTaskCancelled(@Param("taskId") String taskId, @Param("errorMessage") String errorMessage);

    int skipOpenPhases(@Param("taskId") String taskId);

    int insertCancelledMessage(@Param("sessionId") String sessionId,
                               @Param("taskId") String taskId,
                               @Param("content") String content);

    List<Map<String, Object>> selectPhasesByTaskId(@Param("taskId") String taskId);

    Map<String, Object> selectPhaseByCode(@Param("taskId") String taskId,
                                         @Param("phaseCode") String phaseCode);

    List<Map<String, Object>> selectDisplayRecordsByStepKey(@Param("taskId") String taskId,
                                                            @Param("stepKey") String stepKey);

    Map<String, Object> selectToolEventById(@Param("taskId") String taskId,
                                           @Param("id") long id);

    int countHistoryTasks(@Param("skillName") String skillName,
                          @Param("status") String status,
                          @Param("userId") String userId);

    /** 按 skill_name 分组统计任务数（供 /api/dialogues/types Tab 计数）。 */
    List<Map<String, Object>> countTasksGroupBySkillName();

    /** 对话列表总数（按 skill 白名单过滤；空列表表示无匹配）。 */
    int countDialogues(@Param("skillNames") List<String> skillNames);

    /** 对话列表分页（折叠字段由 Service 组装）。 */
    List<Map<String, Object>> selectDialoguesPage(@Param("skillNames") List<String> skillNames,
                                                 @Param("offset") int offset,
                                                 @Param("limit") int limit);

    List<Map<String, Object>> selectHistoryTasks(@Param("skillName") String skillName,
                                                 @Param("status") String status,
                                                 @Param("userId") String userId,
                                                 @Param("offset") int offset,
                                                 @Param("limit") int limit);

    /** 按 msg_type 取最近一条消息（answer / cancelled / user_input 等）。 */
    Map<String, Object> selectLatestMessageByType(@Param("taskId") String taskId,
                                                 @Param("msgType") String msgType);

    /** 人物写报画像标签（成报附属，xw_tag_person_profile）；表不存在时由调用方吞异常。 */
    Map<String, Object> selectPersonProfileByTaskId(@Param("taskId") String taskId);

    /** @deprecated 旧 EAV 表；新任务请用 selectPersonProfileByTaskId */
    List<Map<String, Object>> selectPersonTagsByTaskId(@Param("taskId") String taskId);

    // ---------- 历史删除（按 taskId 清关联） ----------

    int deletePersonProfileByTaskId(@Param("taskId") String taskId);

    int deletePersonTagsByTaskId(@Param("taskId") String taskId);

    int deleteTaskHitsByTaskId(@Param("taskId") String taskId);

    int deleteIngestEventsByTaskId(@Param("taskId") String taskId);

    int deleteToolEventsByTaskId(@Param("taskId") String taskId);

    int deletePhasesByTaskId(@Param("taskId") String taskId);

    int deleteMessagesByTaskId(@Param("taskId") String taskId);

    int deleteDisplayRecordsByTaskId(@Param("taskId") String taskId);

    int deleteCollectImagesByTaskId(@Param("taskId") String taskId);

    int deleteCollectPostsByTaskId(@Param("taskId") String taskId);

    int deleteCollectProfilesByTaskId(@Param("taskId") String taskId);

    int deleteCrossPlatformCandidatesByTaskId(@Param("taskId") String taskId);

    int deleteTaskById(@Param("taskId") String taskId);
}

package com.hermeshq.auth.controller;

import com.hermeshq.auth.service.LoginService;
import com.hermeshq.common.Result;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/**
 * 登录（对齐 hermes-xa {@code POST /api/login}）。
 */
@RestController
@RequestMapping("/api")
public class LoginController {

    @Autowired
    private LoginService loginService;

    /**
     * 账密登录，返回 user_id。
     * <p>
     * 前端传：{@code {"username":"xxx","password":"yyy"}}
     */
    @PostMapping("/login")
    public Result login(@RequestBody(required = false) Map<String, Object> body) {
        String userName = null;
        String passWord = null;
        if (body != null) {
            Object u = body.get("username");
            if (u == null) {
                u = body.get("userName");
            }
            Object p = body.get("password");
            if (p == null) {
                p = body.get("passWord");
            }
            userName = u == null ? null : String.valueOf(u);
            passWord = p == null ? null : String.valueOf(p);
        }
        return loginService.login(userName, passWord);
    }
}

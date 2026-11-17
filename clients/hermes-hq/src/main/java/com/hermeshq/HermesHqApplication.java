package com.hermeshq;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
@MapperScan("com.hermeshq.task.mapper")
public class HermesHqApplication {

    public static void main(String[] args) {
        SpringApplication.run(HermesHqApplication.class, args);
        System.out.println("hermes-hq started (xw_* task API)");
    }
}

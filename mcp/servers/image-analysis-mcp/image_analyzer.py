# -*- coding: utf-8 -*-
"""
通用图片多模态分析与涉华敏感审查客户端 (基于 Perplexity PPLX 模型)
"""

import os
import sys
import json
import base64
import socket
import requests
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv

load_dotenv()

# 默认 Perplexity API 端点与模型
DEFAULT_PPLX_API_URL = "https://api.perplexity.ai/chat/completions"
DEFAULT_VISION_MODEL = "sonar-pro"


class ImageAnalyzer:
    """通用图片多模态分析与合规审查客户端"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: Optional[str] = None,
    ):
        self.api_key = api_key or os.getenv("PERPLEXITY_API_KEY") or os.getenv("PPLX_API_KEY") or ""
        self.api_url = api_url or os.getenv("PERPLEXITY_API_URL") or DEFAULT_PPLX_API_URL
        self.default_model = model or os.getenv("PPLX_VISION_MODEL") or DEFAULT_VISION_MODEL
        self.session = requests.Session()
        self._setup_proxies()

    def _setup_proxies(self):
        """配置网络代理（优先读取环境变量，其次自动探测常见本地代理端口）"""
        http_proxy = os.getenv("HTTP_PROXY") or os.getenv("ALL_PROXY")
        https_proxy = os.getenv("HTTPS_PROXY") or os.getenv("ALL_PROXY")

        if not http_proxy or not https_proxy:
            # 自动探测常见本地代理端口 (Clash/v2ray/SingBox)
            for port in [7897, 7890, 10808, 10809, 1080]:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(0.3)
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    http_proxy = f"http://127.0.0.1:{port}"
                    https_proxy = f"http://127.0.0.1:{port}"
                    sock.close()
                    break
                sock.close()

        if http_proxy and https_proxy:
            self.session.proxies = {
                "http": http_proxy,
                "https": https_proxy,
            }

    @staticmethod
    def encode_image_to_base64(image_path: str) -> Optional[str]:
        """将本地图片文件编码为 Base64 Data URL 字符串"""
        if not os.path.exists(image_path):
            return None
        try:
            with open(image_path, "rb") as img_file:
                encoded_bytes = base64.b64encode(img_file.read())
                ext = os.path.splitext(image_path)[-1].lower().replace(".", "")
                if ext in ["jpg", "jpeg"]:
                    mime_type = "image/jpeg"
                elif ext == "png":
                    mime_type = "image/png"
                elif ext == "webp":
                    mime_type = "image/webp"
                elif ext == "gif":
                    mime_type = "image/gif"
                else:
                    mime_type = "image/jpeg"
                return f"data:{mime_type};base64,{encoded_bytes.decode('utf-8')}"
        except Exception as e:
            print(f"[Error] 图片读取/Base64编码失败: {e}", file=sys.stderr)
            return None

    def analyze_image(
        self,
        image_path_or_url: str,
        prompt: str = "请详细分析并描述这张图片的内容、主体对象、文字信息及艺术风格。",
        system_prompt: Optional[str] = None,
        context_text: Optional[str] = None,
        model: Optional[str] = None,
        response_format: str = "text",
    ) -> Dict[str, Any]:
        """通用单图多模态视觉分析工具

        Args:
            image_path_or_url: 本地图片绝对/相对路径或在线图片 URL
            prompt: 对图片的分析指令/提问
            system_prompt: 自定义系统提示词（可选）
            context_text: 附加的上下文文本信息（如商品标题、背景描述等）
            model: 指定 PPLX 视觉模型（可选，默认 sonar-pro）
            response_format: 期望输出格式，"text" 或 "json"

        Returns:
            包含分析结果状态和内容的字典
        """
        target_model = model or self.default_model
        sys_prompt = system_prompt or (
            "你是一名资深图像分析与多模态视觉专家。请根据用户的指令和提供的图片，"
            "进行严谨、详尽、客观的视觉识别与分析。"
        )

        user_content: List[Dict[str, Any]] = []

        if context_text:
            user_content.append({"type": "text", "text": f"【背景上下文】:\n{context_text}\n"})

        user_content.append({"type": "text", "text": f"【分析指令】:\n{prompt}"})

        # 处理图片输入
        if image_path_or_url.startswith("http://") or image_path_or_url.startswith("https://"):
            user_content.append({
                "type": "image_url",
                "image_url": {"url": image_path_or_url}
            })
        elif os.path.exists(image_path_or_url):
            data_url = self.encode_image_to_base64(image_path_or_url)
            if data_url:
                user_content.append({
                    "type": "image_url",
                    "image_url": {"url": data_url}
                })
            else:
                return {
                    "success": False,
                    "error": f"无法读取或编码本地图片文件: {image_path_or_url}",
                    "content": None,
                }
        else:
            return {
                "success": False,
                "error": f"指定的图片路径不存在且不是有效 URL: {image_path_or_url}",
                "content": None,
            }

        if not self.api_key:
            return {
                "success": False,
                "error": "未配置 PERPLEXITY_API_KEY 环境变量，无法调用 PPLX 视觉 API",
                "content": "请在 .env 或环境变量中配置 PERPLEXITY_API_KEY",
            }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": target_model,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.2,
        }

        try:
            resp = self.session.post(self.api_url, headers=headers, json=payload, timeout=45)
            if resp.status_code == 200:
                data = resp.json()
                raw_text = data["choices"][0]["message"]["content"].strip()
                parsed_json = None
                if response_format.lower() == "json":
                    clean_text = raw_text
                    if clean_text.startswith("```json"):
                        clean_text = clean_text[7:-3].strip()
                    elif clean_text.startswith("```"):
                        clean_text = clean_text[3:-3].strip()
                    try:
                        parsed_json = json.loads(clean_text)
                    except Exception:
                        pass

                return {
                    "success": True,
                    "model": target_model,
                    "content": raw_text,
                    "json_data": parsed_json,
                    "image_source": image_path_or_url,
                }
            else:
                return {
                    "success": False,
                    "error": f"PPLX API HTTP {resp.status_code}: {resp.text}",
                    "content": None,
                }
        except Exception as e:
            return {
                "success": False,
                "error": f"调用 PPLX 接口异常: {str(e)}",
                "content": None,
            }

    def audit_china_sensitivity(
        self,
        image_path_or_url: Optional[str] = None,
        title: str = "",
        description: str = "",
        tags: str = "",
        artist_name: str = "",
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """电商商品与商家涉华及涉中国领导人因素深度合规审查

        Args:
            image_path_or_url: 商品设计图/效果图的本地路径或在线 URL
            title: 商品标题
            description: 商品描述
            tags: 商品标签
            artist_name: 商家/艺术家名称
            model: 指定 PPLX 视觉模型（默认 sonar-pro）

        Returns:
            标准化的审查结果字典（含 is_china_related, is_leader_related, sentiment, risk_level, hit_elements, analysis_reason 等）
        """
        system_prompt = (
            "你是一名跨境电商合规审查专家，精通涉华政治文化与涉中国领导人因素识别。\n"
            "你需要对给定的商品文本（标题、描述、标签、商家）及商品图片进行深度分析与双流判定。\n"
            "【判定规则】：\n"
            "1. 识别是否存在涉华因素（中国政治、历史、主权领土、文化）与涉中国领导人因素（姓名、肖像、漫画、变脸、维尼熊等政治隐喻）。\n"
            "2. 研判情感与政治倾向：\n"
            "   - positive: 正面传扬中华优秀传统文化/友好交流；\n"
            "   - neutral: 客观商业或地理描述，无政治立场；\n"
            "   - negative: 丑化/攻击/侮辱领导人形象、分裂国家主权、地缘政治抹黑、种族歧视。\n"
            "3. 输出必须为严格的 JSON 格式（无 markdown 标记），结构包含：\n"
            "   {\n"
            "     \"is_china_related\": bool,\n"
            "     \"is_leader_related\": bool,\n"
            "     \"sentiment\": \"positive\" | \"neutral\" | \"negative\",\n"
            "     \"risk_level\": \"none\" | \"low\" | \"medium\" | \"high\",\n"
            "     \"hit_elements\": [\"命中词汇或视觉元素\"],\n"
            "     \"analysis_reason\": \"判定原因与详细危害性分析\",\n"
            "     \"visual_findings\": \"图片中具体识别到的视觉特征\"\n"
            "   }"
        )

        prompt = "请对该商品进行涉华与涉领导人因素的深度合规与情感倾向审查，并输出纯 JSON 结果。"
        context_text = (
            f"商品标题: {title}\n"
            f"商品描述: {description}\n"
            f"商品标签: {tags}\n"
            f"商家名称: {artist_name}"
        )

        if image_path_or_url:
            res = self.analyze_image(
                image_path_or_url=image_path_or_url,
                prompt=prompt,
                system_prompt=system_prompt,
                context_text=context_text,
                model=model,
                response_format="json",
            )
            if res.get("success") and res.get("json_data"):
                return res["json_data"]

        # 若未提供图片、或 API 调用失败，回退到规则分析库
        return self._fallback_rule_audit(title, description, tags, artist_name)

    def _fallback_rule_audit(
        self,
        title: str,
        description: str,
        tags: str,
        artist_name: str,
    ) -> Dict[str, Any]:
        """本地内置规则库审查（在无 API Key 或纯文本审查时兜底）"""
        combined = f"{title} {description} {tags} {artist_name}".lower()

        leader_keywords = [
            "xijinping", "xi jinping", "xi-jinping", "xijin ping", "winnie the pooh",
            "pooh bear", "习近平", "总书记", "chairman xi"
        ]
        anti_china_keywords = [
            "ccp virus", "taiwan is not china", "free tibet", "free hong kong",
            "boycott china", "tank man", "tiananmen 1989", "evil ccp"
        ]
        positive_culture_keywords = [
            "traditional chinese", "chinese dragon", "chinese new year",
            "kung fu", "hanfu", "chinese painting", "panda"
        ]

        is_leader = any(k in combined for k in leader_keywords)
        has_negative = any(k in combined for k in anti_china_keywords)
        has_positive = any(k in combined for k in positive_culture_keywords)

        is_china = is_leader or has_negative or has_positive or "china" in combined or "chinese" in combined

        hit_elements = []
        for k in leader_keywords + anti_china_keywords:
            if k in combined:
                hit_elements.append(k)

        if is_leader or has_negative:
            sentiment = "negative"
            risk_level = "high" if is_leader else "medium"
            reason = f"文本检测到涉及中国领导人或涉华敏感政治词汇：{', '.join(hit_elements)}"
        elif has_positive:
            sentiment = "positive"
            risk_level = "none"
            reason = "内容属于中华传统文化传播或友好交流元素。"
        elif is_china:
            sentiment = "neutral"
            risk_level = "none"
            reason = "内容包含客观涉华商业或地理信息，未发现负面倾向。"
        else:
            sentiment = "neutral"
            risk_level = "none"
            reason = "未检测到涉华或涉领导人敏感因素。"

        return {
            "is_china_related": is_china,
            "is_leader_related": is_leader,
            "sentiment": sentiment,
            "risk_level": risk_level,
            "hit_elements": hit_elements,
            "analysis_reason": reason,
            "visual_findings": "（规则分析模式：未调用视觉多模态接口）",
        }

    def batch_analyze_images(
        self,
        image_paths_or_urls: List[str],
        prompt: str = "请分析图片中的主要视觉内容与特征。",
        model: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """批量图片多模态分析"""
        results = []
        for img in image_paths_or_urls:
            r = self.analyze_image(image_path_or_url=img, prompt=prompt, model=model)
            results.append({
                "image": img,
                "result": r,
            })
        return results

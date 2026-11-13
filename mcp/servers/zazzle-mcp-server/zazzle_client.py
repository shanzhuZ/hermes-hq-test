import base64
import hashlib
import json
import logging
import os
import random
import re
import socket
import sys
import time
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# ── 日志与基础配置 ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("zazzle_client")

BASE_URL = "https://www.zazzle.com"
DEFAULT_TIMEOUT = 25

# 默认存储基础目录：优先读取环境变量 ZAZZLE_DATA_DIR，默认为项目内部 data 目录
DEFAULT_BASE_DATA_DIR = os.getenv("ZAZZLE_DATA_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data"
)

# ── HTTP 引擎（优先使用 curl_cffi 模拟浏览器 TLS 指纹绕过反爬） ──────────────────
try:
    from curl_cffi import requests as curl_requests
    USE_CURL_CFFI = True
except ImportError:
    import requests as curl_requests  # type: ignore
    USE_CURL_CFFI = False
    log.warning("curl_cffi 未安装，降级使用标准 requests（可能触发反爬 403）")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
]


def _detect_local_proxy() -> Optional[str]:
    """若环境变量未指定代理，探测本地常用活动代理端口"""
    for port in [7897, 7890, 10808, 10809, 1080, 8080, 8888, 8889]:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.3)
            r = s.connect_ex(("127.0.0.1", port))
            s.close()
            if r == 0:
                return f"http://127.0.0.1:{port}"
        except Exception:
            pass
    return None


def _get_proxies() -> Optional[Dict[str, str]]:
    """获取代理配置（优先读取环境变量，其次自动探测本地代理）"""
    http_proxy = os.getenv("HTTP_PROXY") or os.getenv("http_proxy")
    https_proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy") or os.getenv("ALL_PROXY")

    if not http_proxy and not https_proxy:
        detected = _detect_local_proxy()
        if detected:
            http_proxy = detected
            https_proxy = detected

    proxies = {}
    if http_proxy:
        proxies["http"] = http_proxy
    if https_proxy:
        proxies["https"] = https_proxy
    return proxies or None


def _get_headers() -> Dict[str, str]:
    """生成标准浏览器请求头"""
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
    }


def _clean_text(val: Any) -> Optional[str]:
    """清理字符串中的空白符与换行"""
    if val is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(val)).strip()
    return cleaned or None


def _clean_js_escapes(s: str) -> str:
    """修复内嵌 JS 数据中的非标准转义（如 \\'、非法转义符等），使之符合标准 JSON 格式"""
    s = re.sub(r"\\'", "'", s)
    # 商品 attributes 里的内容引号被写成连续多个反斜杠加引号（如 holidayset=\\"[]\\"），
    # 严格 JSON 会把它当成字符串提前结束，统一归一为标准转义引号
    s = re.sub(r'\\{2,}"', r'\\"', s)
    s = re.sub(r'\\([^"\\/bfnrtu])', r'\1', s)
    return s


def _extract_balanced_json(raw: str, key: str, is_array: bool = True) -> Optional[str]:
    """在文本中查找 key 后的第一个平衡的 JSON 对象 {...} 或数组 [...]"""
    idx = raw.find(key)
    if idx < 0:
        return None
    start_char = "[" if is_array else "{"
    end_char = "]" if is_array else "}"
    start = raw.find(start_char, idx)
    if start < 0:
        return None

    depth = 0
    in_str = False
    esc = False
    for j in range(start, len(raw)):
        c = raw[j]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == start_char:
                depth += 1
            elif c == end_char:
                depth -= 1
                if depth == 0:
                    return raw[start : j + 1]
    return None


def _sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符"""
    return re.sub(r'[\\/*?:"<>|]', "_", str(name)).strip()


class ZazzleClient:
    """Zazzle 平台商品采集客户端（支持关键词搜索、商品详情与卖家店铺数据提取、图片下载与 JSON 存储）"""

    def __init__(self, data_dir: Optional[str] = None):
        self.proxies = _get_proxies()
        if USE_CURL_CFFI:
            self.session = curl_requests.Session(
                impersonate="chrome124",
                proxies=self.proxies,
            )
        else:
            self.session = curl_requests.Session()
            if self.proxies:
                self.session.proxies.update(self.proxies)
            self.session.headers.update(_get_headers())
        self.data_dir = data_dir or DEFAULT_BASE_DATA_DIR

    def _resolve_data_dir(self, custom_path: Optional[str] = None) -> str:
        """解析存储根目录"""
        path = custom_path or self.data_dir
        os.makedirs(path, exist_ok=True)
        return path

    def _save_json(self, data: Dict[str, Any], file_path: str) -> str:
        """保存格式化的 JSON 数据"""
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return file_path

    def _download_image(
        self,
        img_url: str,
        save_dir: str,
        file_name: Optional[str] = None,
    ) -> Optional[str]:
        """下载单个图片到指定目录并返回本地绝对路径（自动处理 Referer 与防占位图校验）"""
        if not img_url or not img_url.startswith("http"):
            return None
        try:
            os.makedirs(save_dir, exist_ok=True)
            if not file_name:
                ext = ".jpg"
                if ".png" in img_url.lower():
                    ext = ".png"
                elif ".webp" in img_url.lower():
                    ext = ".webp"
                elif ".gif" in img_url.lower():
                    ext = ".gif"
                file_name = f"img_{abs(hash(img_url)) % 100000000}{ext}"

            clean_name = _sanitize_filename(file_name)
            local_path = os.path.join(save_dir, clean_name)

            if os.path.exists(local_path) and os.path.getsize(local_path) > 1024:
                return local_path

            img_headers = {"User-Agent": random.choice(USER_AGENTS)}
            if "zcache.com" in img_url or "zazzle.com" in img_url:
                img_headers["Referer"] = BASE_URL + "/"

            resp = self.session.get(img_url, headers=img_headers, timeout=DEFAULT_TIMEOUT)
            if resp.status_code == 200 and resp.content:
                # 过滤过小的占位图
                if len(resp.content) < 1024:
                    return None
                with open(local_path, "wb") as f:
                    f.write(resp.content)
                return local_path
        except Exception as e:
            log.warning("图片下载异常: %s, URL: %s", e, img_url[:60])
        return None

    def _request(self, url: str, retries: int = 3) -> Optional[str]:
        """执行带重试和反爬拦截检测的 GET 请求，返回原始 HTML 文本"""
        for attempt in range(1, retries + 1):
            try:
                headers = _get_headers()
                resp = self.session.get(url, headers=headers, timeout=DEFAULT_TIMEOUT)
                if resp.status_code == 200:
                    text = resp.text
                    if "Robot or human?" in text[:5000] or len(text) < 10000:
                        log.warning("[尝试 %d/%d] 疑似被 Zazzle 反爬拦截，等待后重试...", attempt, retries)
                        time.sleep(3 + random.uniform(1, 3))
                        continue
                    return text
                elif resp.status_code == 404:
                    log.warning("404 页面不存在: %s", url)
                    return None
                else:
                    log.warning("[尝试 %d/%d] HTTP %s: %s", attempt, retries, resp.status_code, url)
                    time.sleep(2)
            except Exception as e:
                log.warning("[尝试 %d/%d] 请求异常: %s", attempt, retries, e)
                time.sleep(3)
        log.error("请求失败（已达最大重试次数）: %s", url)
        return None

    # ── 1. 关键词搜索 ────────────────────────────────────────────────────────
    def search(
        self,
        query: str,
        page: int = 1,
        sort_order: Optional[str] = "popularity",
        category: Optional[str] = None,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """关键词搜索 Zazzle 商品列表

        Args:
            query: 搜索关键词，例如 "xi jinping", "vintage cat", "funny programmer"
            page: 页码（默认为 1）
            sort_order: 排序方式 (popularity, newest, price_asc, price_desc 等)
            category: 品类筛选
            save_json: 是否将搜索结果保存为本地 JSON
            download_images: 是否自动下载搜索商品预览图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        query_cleaned = query.strip() if query else ""
        encoded_q = urllib.parse.quote_plus(query_cleaned)
        
        # 构造搜索 URL
        url = f"{BASE_URL}/s/{encoded_q}"
        params = []
        if page > 1:
            params.append(f"pg={page}")
        if sort_order and sort_order != "popularity":
            params.append(f"sort={urllib.parse.quote(sort_order)}")
        if category:
            params.append(f"dp={urllib.parse.quote(category)}")
        if params:
            url += "?" + "&".join(params)

        log.info("--- 正在搜索 Zazzle: query='%s', page=%d, url=%s", query_cleaned, page, url)
        raw_html = self._request(url)
        if not raw_html:
            return {
                "query": query_cleaned,
                "page": page,
                "error": "Failed to retrieve search results from Zazzle (request failed or blocked)",
                "items": [],
            }

        items: List[Dict[str, Any]] = []

        # 方案 A：优先从内嵌 JS 对象 `"products": [...]` 提取完整结构化商品数据
        products_json_str = _extract_balanced_json(raw_html, '"products":[', is_array=True)
        if products_json_str:
            try:
                cleaned_json_str = _clean_js_escapes(products_json_str)
                products_data = json.loads(cleaned_json_str)
                for p in products_data:
                    pid = str(p.get("id") or "")
                    if not pid:
                        continue
                    link_url = p.get("linkUrl") or ""
                    if link_url and not link_url.startswith("http"):
                        link_url = urllib.parse.urljoin(BASE_URL, link_url)

                    store_name = p.get("storeName") or p.get("storeHandle") or ""
                    store_handle = p.get("storeHandle") or ""
                    store_url = f"{BASE_URL}/store/{store_handle}" if store_handle else None

                    price_val = p.get("price")
                    price_str = f"${price_val:.2f}" if isinstance(price_val, (int, float)) else str(price_val or "")

                    img_url = p.get("imageUrl") or ""

                    item_dict = {
                        "product_id": pid,
                        "title": _clean_text(p.get("titleSeo") or p.get("description") or ""),
                        "product_type": p.get("productType"),
                        "price": price_str,
                        "currency": "USD",
                        "url": link_url,
                        "image_url": img_url,
                        "store_id": str(p.get("storeId") or ""),
                        "store_name": store_name,
                        "store_handle": store_handle,
                        "store_url": store_url,
                        "keywords": p.get("keywords"),
                        "promo_label": p.get("promoLabel"),
                        "strike_through_info": p.get("strikeThroughInfo"),
                        "local_image": None,
                    }
                    items.append(item_dict)
            except Exception as e:
                log.warning("解析搜索页面 products JSON 失败，准备降级为 DOM 解析: %s", e)

        # 方案 B：若方案 A 未获取到数据，降级为 DOM 解析
        if not items:
            soup = BeautifulSoup(raw_html, "html.parser")
            seen_ids = set()
            for a in soup.find_all("a", href=lambda h: h and re.search(r"[-_](\d{12,20})", str(h))):
                href = a.get("href")
                if not href or "/related" in href:
                    continue
                m = re.search(r"[-_](\d{12,20})", href)
                if not m:
                    continue
                pid = m.group(1)
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)

                full_url = urllib.parse.urljoin(BASE_URL, href)

                # 优先取 a 标签自身的图片与文本，避免跨卡片取值导致标题/图片错位
                img_tag = a.find("img")
                title = _clean_text(a.text) or ""
                img_url = (img_tag.get("src") or img_tag.get("data-src")) if img_tag else None
                if img_tag and img_tag.get("alt") and not title:
                    title = _clean_text(img_tag.get("alt")) or ""

                if not img_url or not title:
                    cell = a.find_parent(
                        "div",
                        class_=lambda c: c
                        and any(k in str(c).lower() for k in ["cell", "card", "grid", "item"]),
                    ) or a.parent
                    if cell:
                        if not img_url:
                            c_img = cell.find("img", src=lambda s: s and "rlv.zcache.com" in str(s))
                            if c_img:
                                img_url = c_img.get("src") or c_img.get("data-src")
                                if not title and c_img.get("alt"):
                                    title = _clean_text(c_img.get("alt")) or ""
                        if not title:
                            for ca in cell.find_all("a"):
                                if _clean_text(ca.text):
                                    title = _clean_text(ca.text)
                                    break

                if not title:
                    slug = href.split("/")[-1].split("?")[0]
                    slug = re.sub(r"[-_]\d{12,20}$", "", slug)
                    title = slug.replace("_", " ").replace("-", " ").title()

                price = None
                cell_for_price = a.find_parent("div") or a
                pm = re.search(r"(\$\d+(?:\.\d{2})?)", cell_for_price.text)
                if pm:
                    price = pm.group(1)

                items.append({
                    "product_id": pid,
                    "title": title,
                    "product_type": None,
                    "price": price,
                    "currency": "USD",
                    "url": full_url,
                    "image_url": img_url,
                    "store_id": None,
                    "store_name": None,
                    "store_handle": None,
                    "store_url": None,
                    "keywords": None,
                    "promo_label": None,
                    "strike_through_info": None,
                    "local_image": None,
                })

        # 图片下载处理
        base_dir = self._resolve_data_dir(save_dir)
        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        img_dir = os.path.join(base_dir, "images", f"search_{_sanitize_filename(query_cleaned)}_p{page}_{now_str}")

        if download_images and items:
            download_limit = len(items) if max_download_images <= 0 else min(max_download_images, len(items))
            for i in range(download_limit):
                it = items[i]
                if it.get("image_url"):
                    fname = f"product_{it['product_id']}.jpg"
                    local_img = self._download_image(it["image_url"], img_dir, fname)
                    it["local_image"] = local_img

        result = {
            "query": query_cleaned,
            "page": page,
            "sort_order": sort_order,
            "total_items_on_page": len(items),
            "items": items,
            "storage": {
                "json_path": None,
                "images_dir": img_dir if download_images else None,
            },
        }

        # 保存搜索结果 JSON
        if save_json:
            json_file = os.path.join(
                base_dir,
                "json",
                f"search_{_sanitize_filename(query_cleaned)}_p{page}_{now_str}.json",
            )
            result["storage"]["json_path"] = self._save_json(result, json_file)

        return result

    # ── 2. 商品详情提取 ──────────────────────────────────────────────────────
    def get_details(
        self,
        product_url_or_id: str,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取 Zazzle 单个商品的完整详情（含 Schema.org 结构化信息、多款式图片与卖家链接）。

        Args:
            product_url_or_id: 商品完整链接或产品 ID（例如 "235990826333016331" 或 "https://www.zazzle.com/xi_jinping...-235990826333016331"）
            save_json: 是否将商品详情结构化保存为本地 JSON 文件
            download_images: 是否将该商品的各角度/款式高清预览图下载到本地
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        raw_input = str(product_url_or_id).strip()
        if raw_input.startswith("http"):
            url = raw_input
            pid_match = re.search(r"[-_](\d{12,20})(?:[/?]|$)", url)
            product_id = pid_match.group(1) if pid_match else ""
        else:
            product_id = raw_input
            url = f"{BASE_URL}/-{product_id}"

        log.info("--- 正在获取 Zazzle 商品详情: ID=%s, URL=%s", product_id, url)
        raw_html = self._request(url)
        if not raw_html:
            return {
                "product_id": product_id,
                "url": url,
                "error": "Failed to retrieve product details from Zazzle (request failed or blocked)",
            }

        soup = BeautifulSoup(raw_html, "html.parser")
        result: Dict[str, Any] = {
            "name": "",
            "product_id": product_id,
            "url": url,
            "image_url": "",
            "images": [],
            "description": "",
            "store_name": "",
            "store_url": "",
            "price": "",
            "currency": "USD",
            "rating": "",
            "review_count": "",
            "category": "",
            "format": "",
            "availability": "",
            "features": [],
            "details": {},
            "local_images": [],
            "storage": {
                "json_path": None,
                "images_dir": None,
            },
        }

        # ── A. JSON-LD 结构化数据提取（Product + BreadcrumbList） ──
        product_ld = None
        breadcrumb_ld = None
        for block in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', raw_html, re.S):
            try:
                data = json.loads(block)
                graph = data.get("@graph") if isinstance(data, dict) else ([data] if isinstance(data, dict) else None)
                if not graph:
                    continue
                for node in graph:
                    if isinstance(node, dict):
                        if node.get("@type") == "Product" and product_ld is None:
                            product_ld = node
                        elif node.get("@type") == "BreadcrumbList" and breadcrumb_ld is None:
                            breadcrumb_ld = node
            except Exception:
                continue

        # 商品名称
        if product_ld and product_ld.get("name"):
            result["name"] = _clean_text(product_ld["name"])
        if not result["name"]:
            og_t = soup.find("meta", attrs={"property": "og:title"})
            if og_t and og_t.get("content"):
                result["name"] = _clean_text(og_t["content"])
        if not result["name"]:
            t = soup.title.get_text() if soup.title else ""
            result["name"] = re.sub(r"\s*\|\s*Zazzle\s*$", "", t).strip()

        # 商品图片
        images_found: List[str] = []
        if product_ld and product_ld.get("image"):
            img_val = product_ld["image"]
            if isinstance(img_val, list):
                images_found.extend(img_val)
            elif isinstance(img_val, str):
                images_found.append(img_val)

        og_img = soup.find("meta", attrs={"property": "og:image"})
        if og_img and og_img.get("content") and og_img["content"] not in images_found:
            images_found.append(og_img["content"])

        # 从页面中提取所有高清产品渲染图 (rlv.zcache.com)
        for img in soup.find_all("img", src=lambda s: s and "rlv.zcache.com/svc/view" in str(s)):
            src = img.get("src")
            if src and src not in images_found:
                images_found.append(src)

        result["images"] = images_found
        result["image_url"] = images_found[0] if images_found else ""

        # 商品描述
        if product_ld and product_ld.get("description"):
            result["description"] = _clean_text(product_ld["description"])

        # 店铺名称与店铺主页
        if product_ld:
            brand = product_ld.get("brand")
            if isinstance(brand, dict):
                if brand.get("name"):
                    result["store_name"] = brand["name"]
                if brand.get("url"):
                    result["store_url"] = brand["url"]

        # 价格与货币
        if product_ld:
            offers = product_ld.get("offers")
            if isinstance(offers, dict) and offers.get("price"):
                p_val = offers["price"]
                cur = offers.get("priceCurrency", "USD")
                result["currency"] = cur
                result["price"] = f"${p_val}" if cur == "USD" else f"{p_val} {cur}"

        # 分类面包屑
        if breadcrumb_ld:
            items = breadcrumb_ld.get("itemListElement", [])
            names = [it.get("name", "") for it in items if isinstance(it, dict) and it.get("name")]
            if names:
                result["category"] = " > ".join(names)

        # ── B. 正则提取内嵌数据（样式、部门、参数） ──
        m_format = re.search(r'"titleCyo":"([^"]+)"', raw_html)
        if m_format:
            result["format"] = m_format.group(1)

        d: Dict[str, Any] = {}
        if product_id:
            d["Product ID"] = product_id
        m_dept = re.search(r'"departmentName":"([^"]+)"', raw_html)
        if m_dept:
            d["Department"] = _clean_js_escapes(m_dept.group(1))
        m_created = re.search(r'"dateCreated":"([^"]+)"', raw_html)
        if m_created:
            d["Created"] = m_created.group(1)
        m_views = re.search(r'"viewCount":(\d+)', raw_html)
        if m_views:
            d["View Count"] = m_views.group(1)

        # 款式选项
        styles = []
        for sm in re.finditer(r'aria-label="([^"]{2,60})"\s+aria-pressed="(?:true|false)"\s+class="ChipThumbnail_root', raw_html):
            lbl = sm.group(1).strip()
            if lbl not in styles:
                styles.append(lbl)
        if styles:
            d["Available Styles"] = " | ".join(styles)

        # 颜色与尺寸
        colors = list(dict.fromkeys(re.findall(r'"color":"([^"]+)"', raw_html)))[:20]
        sizes = list(dict.fromkeys(re.findall(r'"size":"([^"]+)"', raw_html)))[:20]
        if colors:
            d["Colors"] = " | ".join(colors)
        if sizes:
            d["Sizes"] = " | ".join(sizes)

        result["details"] = d

        # 卖点（attributeDescription 列表）
        m_attr = re.search(r'"attributeDescription":"(.*?)","(?:autoTranslation|titleCyo|departmentName)', raw_html)
        if m_attr:
            seg = m_attr.group(1).replace("\\r\\n", "\n").replace("\\n", "\n")
            seg = _clean_js_escapes(seg)
            desc_soup = BeautifulSoup(seg, "html.parser")
            feats = [_clean_text(li.get_text()) for li in desc_soup.select("li") if _clean_text(li.get_text())]
            if feats:
                result["features"] = feats
            if not result["description"]:
                p_tag = desc_soup.find("p")
                if p_tag:
                    result["description"] = _clean_text(p_tag.get_text())

        if "Available now" in raw_html or "In Stock" in raw_html:
            result["availability"] = "Available"

        # 评分与评论数
        m_rate = re.search(r'"ratingValue"\s*:\s*"?([\d.]+)"?', raw_html)
        if m_rate:
            result["rating"] = f"{m_rate.group(1)} out of 5 stars"
        m_rev = re.search(r'(\d[\d,]*)\s*\(?\s*(?:review|rating)s?', raw_html, re.I)
        if m_rev:
            ctx = raw_html[max(0, m_rev.start() - 80) : m_rev.start()]
            if "zi_" not in ctx and "PG13" not in ctx:
                result["review_count"] = m_rev.group(1)

        # ── C. 下载图片 ──
        base_dir = self._resolve_data_dir(save_dir)
        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_pid = product_id or hashlib.md5(url.encode()).hexdigest()[:10]
        img_dir = os.path.join(base_dir, "images", f"product_{safe_pid}_{now_str}")

        if download_images and result["images"]:
            download_limit = len(result["images"]) if max_download_images <= 0 else min(max_download_images, len(result["images"]))
            for i in range(download_limit):
                img_u = result["images"][i]
                fname = f"product_{safe_pid}_{i+1}.jpg"
                local_path = self._download_image(img_u, img_dir, fname)
                if local_path:
                    result["local_images"].append(local_path)
            result["storage"]["images_dir"] = img_dir

        # ── D. 保存 JSON ──
        if save_json:
            json_file = os.path.join(base_dir, "json", f"product_{safe_pid}_{now_str}.json")
            result["storage"]["json_path"] = self._save_json(result, json_file)

        return result

    # ── 3. 卖家/店铺信息提取 ────────────────────────────────────────────────
    def get_artist(
        self,
        artist_name_or_url: str,
        page: int = 1,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取 Zazzle 卖家/艺术家店铺信息及设计作品列表。

        Args:
            artist_name_or_url: 艺术家用户名、店铺 Handle 或店铺 URL (例如 "LambertaupIbQE", "https://www.zazzle.com/store/lambertaupibqe")
            page: 店铺作品列表页码（默认为 1）
            save_json: 是否保存为本地 JSON
            download_images: 是否自动下载作品预览图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        raw_input = str(artist_name_or_url).strip().rstrip("/")
        if "/store/" in raw_input:
            store_handle = raw_input.split("/store/")[-1].split("?")[0].strip("/")
            store_handle = urllib.parse.unquote(store_handle)
        else:
            store_handle = raw_input.split("/")[-1].split("?")[0].strip("/")
            store_handle = urllib.parse.unquote(store_handle)

        url = f"{BASE_URL}/store/{urllib.parse.quote(store_handle)}/products"
        if page > 1:
            url += f"?pg={page}"

        log.info("--- 正在获取 Zazzle 卖家店铺: handle='%s', page=%d, url=%s", store_handle, page, url)
        raw_html = self._request(url)
        if not raw_html:
            # 备用尝试基础主页
            fallback_url = f"{BASE_URL}/store/{urllib.parse.quote(store_handle)}"
            raw_html = self._request(fallback_url)
            url = fallback_url
        if not raw_html:
            return {
                "store_name": store_handle,
                "store_handle": store_handle,
                "url": url,
                "error": f"Failed to retrieve store page '{store_handle}' from Zazzle",
                "products": [],
            }

        soup = BeautifulSoup(raw_html, "html.parser")
        
        # 提取店铺基础信息
        store_name = store_handle
        m_sname = re.search(r'"storeName":"([^"]+)"', raw_html)
        if m_sname:
            store_name = m_sname.group(1)

        # 提取 profileId 与关于介绍
        profile_id = ""
        m_pid = re.search(r'"profileId":"(\d+)"', raw_html)
        if m_pid:
            profile_id = m_pid.group(1)

        about_text = ""
        m_about = re.search(r'"aboutText":"([^"]*)"', raw_html)
        if m_about:
            about_text = _clean_js_escapes(m_about.group(1))

        # 提取横幅与头像图
        banner_url = ""
        m_banner = re.search(r'"bannerImageUrl":"([^"]+)"', raw_html)
        if m_banner:
            banner_url = m_banner.group(1)

        avatar_url = ""
        m_avatar = re.search(r'"avatarImageUrl":"([^"]+)"', raw_html)
        if m_avatar:
            avatar_url = m_avatar.group(1)

        # 提取该店铺发布的作品列表
        products: List[Dict[str, Any]] = []
        products_json_str = _extract_balanced_json(raw_html, '"products":[', is_array=True)
        if products_json_str:
            try:
                cleaned_json_str = _clean_js_escapes(products_json_str)
                products_data = json.loads(cleaned_json_str)
                for p in products_data:
                    pid = str(p.get("id") or "")
                    if not pid:
                        continue
                    link_u = p.get("linkUrl") or ""
                    if link_u and not link_u.startswith("http"):
                        link_u = urllib.parse.urljoin(BASE_URL, link_u)

                    price_val = p.get("price")
                    price_str = f"${price_val:.2f}" if isinstance(price_val, (int, float)) else str(price_val or "")

                    products.append({
                        "product_id": pid,
                        "title": _clean_text(p.get("titleSeo") or p.get("description") or ""),
                        "price": price_str,
                        "currency": "USD",
                        "url": link_u,
                        "image_url": p.get("imageUrl"),
                        "product_type": p.get("productType"),
                        "local_image": None,
                    })
            except Exception as e:
                log.warning("解析店铺作品列表 JSON 失败: %s", e)

        # 店铺页作品通常只渲染在 DOM 中（无内嵌 products 数组），降级为 DOM 解析
        if not products:
            seen_ids = set()
            for a in soup.find_all("a", href=lambda h: h and re.search(r"[-_](\d{12,20})", str(h))):
                href = a.get("href")
                if not href or "/related" in href:
                    continue
                m = re.search(r"[-_](\d{12,20})", href)
                if not m:
                    continue
                pid = m.group(1)
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)

                # 优先取 a 标签自身的图片与文本，避免跨卡片串行导致标题/图片错位
                img_tag = a.find("img")
                title = _clean_text(a.text) or ""
                img_url = (img_tag.get("src") or img_tag.get("data-src")) if img_tag else None
                if img_tag and img_tag.get("alt") and not title:
                    title = _clean_text(img_tag.get("alt")) or ""

                if not img_url or not title:
                    cell = a.find_parent(
                        "div",
                        class_=lambda c: c
                        and any(k in str(c).lower() for k in ["cell", "card", "grid", "item"]),
                    ) or a.parent
                    if cell:
                        if not img_url:
                            c_img = cell.find("img", src=lambda s: s and "rlv.zcache.com" in str(s))
                            if c_img:
                                img_url = c_img.get("src") or c_img.get("data-src")
                                if not title and c_img.get("alt"):
                                    title = _clean_text(c_img.get("alt")) or ""
                        if not title:
                            for ca in cell.find_all("a"):
                                if _clean_text(ca.text):
                                    title = _clean_text(ca.text)
                                    break

                if not title:
                    slug = href.split("/")[-1].split("?")[0]
                    slug = re.sub(r"[-_]\d{12,20}$", "", slug)
                    title = slug.replace("_", " ").replace("-", " ").title()

                price = None
                cell_for_price = a.find_parent("div") or a
                pm = re.search(r"(\$\d+(?:\.\d{2})?)", cell_for_price.text)
                if pm:
                    price = pm.group(1)

                products.append({
                    "product_id": pid,
                    "title": title,
                    "price": price,
                    "currency": "USD",
                    "url": urllib.parse.urljoin(BASE_URL, href),
                    "image_url": img_url,
                    "product_type": None,
                    "local_image": None,
                })

        # 图片下载
        base_dir = self._resolve_data_dir(save_dir)
        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        img_dir = os.path.join(base_dir, "images", f"artist_{_sanitize_filename(store_handle)}_p{page}_{now_str}")

        if download_images and products:
            download_limit = len(products) if max_download_images <= 0 else min(max_download_images, len(products))
            for i in range(download_limit):
                p = products[i]
                if p.get("image_url"):
                    fname = f"product_{p['product_id']}.jpg"
                    local_img = self._download_image(p["image_url"], img_dir, fname)
                    p["local_image"] = local_img

        result = {
            "store_name": store_name,
            "store_handle": store_handle,
            "profile_id": profile_id,
            "store_url": url,
            "about_text": about_text,
            "banner_image_url": banner_url,
            "avatar_image_url": avatar_url,
            "page": page,
            "total_products_on_page": len(products),
            "products": products,
            "storage": {
                "json_path": None,
                "images_dir": img_dir if download_images else None,
            },
        }

        # 保存 JSON
        if save_json:
            json_file = os.path.join(
                base_dir,
                "json",
                f"artist_{_sanitize_filename(store_handle)}_p{page}_{now_str}.json",
            )
            result["storage"]["json_path"] = self._save_json(result, json_file)

        return result

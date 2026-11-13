import inspect
import json
import logging
import os
import platform
import random
import re
import socket
import threading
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
log = logging.getLogger("walmart_client")

BASE_URL = "https://www.walmart.com"
DEFAULT_TIMEOUT = 25

# 默认存储基础目录：优先读取环境变量 WALMART_DATA_DIR，默认为项目内部 data 目录
DEFAULT_BASE_DATA_DIR = os.getenv("WALMART_DATA_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data"
)

# 浏览器空闲多久后自动关闭（秒），避免常驻占用资源
BROWSER_IDLE_TIMEOUT = int(os.getenv("WALMART_BROWSER_IDLE_TIMEOUT", "300"))
# 单页取回后的静置等待（秒），给客户端渲染留时间
PAGE_SETTLE_SECONDS = float(os.getenv("WALMART_PAGE_SETTLE", "3"))
# 被 PerimeterX 拦截后的最大重试次数
MAX_BLOCK_RETRIES = int(os.getenv("WALMART_MAX_RETRIES", "4"))

# 是否启用 Xvfb 虚拟显示：Linux 下默认开启，使浏览器能在无桌面服务器上以有头模式运行。
# Windows 无 Xvfb，只能依赖真实桌面会话。
_xvfb_env = os.getenv("WALMART_USE_XVFB")
USE_XVFB = (
    platform.system() == "Linux"
    if _xvfb_env is None
    else str(_xvfb_env).strip().lower() not in ("0", "false", "no")
)


def _is_wsl() -> bool:
    """判断当前是否运行在 WSL 中"""
    if os.getenv("WSL_DISTRO_NAME"):
        return True
    try:
        with open("/proc/version", "r", encoding="utf-8", errors="ignore") as f:
            return "microsoft" in f.read().lower()
    except Exception:
        return False


# MCP 跑在 WSL 里时，落盘路径形如 /mnt/d/...，而下游的 image-analysis MCP 运行在 Windows，
# 直接拿这种路径读不到文件，因此对外返回时统一回译成 D:\... 形式。
_path_style = (os.getenv("WALMART_PATH_STYLE") or "auto").strip().lower()
EXPORT_WINDOWS_PATH = _path_style == "windows" or (_path_style == "auto" and _is_wsl())


def _export_path(p: Optional[str]) -> Optional[str]:
    """把 /mnt/d/xxx 形式的 WSL 路径回译为 Windows 盘符路径，供 Windows 侧工具直接读取"""
    if not p or not EXPORT_WINDOWS_PATH:
        return p
    m = re.match(r"^/mnt/([a-zA-Z])/(.*)$", str(p))
    if not m:
        return p
    return m.group(1).upper() + ":\\" + m.group(2).replace("/", "\\")


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]

# ── 图片下载引擎（图片 CDN 无盾，用 curl_cffi 直连即可） ────────────────────────
try:
    from curl_cffi import requests as curl_requests
    USE_CURL_CFFI = True
except ImportError:
    import requests as curl_requests  # type: ignore
    USE_CURL_CFFI = False
    log.warning("curl_cffi 未安装，图片下载降级使用标准 requests")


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


def _get_proxy_url() -> Optional[str]:
    """获取代理地址（优先读取环境变量，其次自动探测本地代理）"""
    proxy = (
        os.getenv("HTTPS_PROXY")
        or os.getenv("https_proxy")
        or os.getenv("HTTP_PROXY")
        or os.getenv("http_proxy")
        or os.getenv("ALL_PROXY")
    )
    return proxy or _detect_local_proxy()


def _proxy_host_port() -> Optional[str]:
    """把代理 URL 转成 SeleniumBase 需要的 host:port 形式"""
    proxy = _get_proxy_url()
    if not proxy:
        return None
    return re.sub(r"^\w+://", "", proxy).rstrip("/")


def _clean_text(val: Any) -> Optional[str]:
    """清理字符串中的空白符与换行"""
    if val is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(val)).strip()
    return cleaned or None


def _sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符"""
    return re.sub(r'[\\/*?:"<>|]', "_", str(name)).strip()


def _extract_next_data(html: str) -> Optional[Dict[str, Any]]:
    """从页面中提取 Next.js 注入的 __NEXT_DATA__ 结构化数据"""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception as e:
        log.warning("__NEXT_DATA__ 解析失败: %s", e)
        return None


def _initial_data(html: str) -> Dict[str, Any]:
    """取 __NEXT_DATA__ 中的 props.pageProps.initialData 节点"""
    data = _extract_next_data(html)
    if not data:
        return {}
    return (data.get("props") or {}).get("pageProps", {}).get("initialData") or {}


def _pick_price(price_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """从 Walmart 的 priceInfo 结构中提取展示价与原价（不同页面字段形态不一致，做兼容）"""
    info = price_info or {}
    current = info.get("currentPrice") or {}
    was = info.get("wasPrice") or {}

    price = None
    if isinstance(current, dict):
        price = current.get("priceString") or current.get("price")
    if not price:
        price = info.get("linePriceDisplay") or info.get("linePrice") or info.get("itemPrice")

    was_price = None
    if isinstance(was, dict):
        was_price = was.get("priceString") or was.get("price")
    if not was_price:
        was_price = info.get("wasPrice") if isinstance(info.get("wasPrice"), str) else None

    return {
        "price": _clean_text(price),
        "was_price": _clean_text(was_price),
        "unit_price": _clean_text(info.get("unitPrice")),
        "shipping_price": _clean_text(info.get("shipPrice")),
        "currency": "USD",
    }


def _abs_url(path: Optional[str]) -> Optional[str]:
    """把站内相对路径补全为绝对地址"""
    if not path:
        return None
    if path.startswith("http"):
        return path
    return urllib.parse.urljoin(BASE_URL, path)


def _parse_search_items(init: Dict[str, Any]) -> List[Dict[str, Any]]:
    """从 searchResult.itemStacks 聚合所有真实商品（跳过广告占位）"""
    sr = init.get("searchResult") or {}
    items: List[Dict[str, Any]] = []
    seen = set()

    for stack in sr.get("itemStacks") or []:
        for p in stack.get("items") or []:
            if p.get("__typename") != "Product":
                continue
            item_id = str(p.get("usItemId") or "")
            if not item_id or item_id in seen:
                continue
            seen.add(item_id)

            image_info = p.get("imageInfo") or {}
            price = _pick_price(p.get("priceInfo"))

            items.append({
                "item_id": item_id,
                "title": _clean_text(p.get("name")),
                "brand": _clean_text(p.get("brand")),
                "url": _abs_url(p.get("canonicalUrl")),
                "image_url": image_info.get("thumbnailUrl"),
                "price": price["price"],
                "was_price": price["was_price"],
                "currency": price["currency"],
                "rating": p.get("averageRating"),
                "review_count": p.get("numberOfReviews"),
                "seller_name": _clean_text(p.get("sellerName")),
                "seller_id": p.get("sellerId"),
                "catalog_seller_id": p.get("catalogSellerId"),
                "product_type": p.get("type"),
                "availability": _clean_text(p.get("availabilityStatusDisplayValue")),
                "sponsored": bool(p.get("isSponsoredFlag")),
                "local_image": None,
            })
    return items


class WalmartClient:
    """Walmart 平台商品采集客户端

    Walmart 使用 PerimeterX 防护（"Robot or human?" 长按验证），纯 HTTP 请求 100% 被拦，
    且无头浏览器会被识别，因此采用常驻的有头 UC 浏览器会话采集，图片下载走 CDN 直连。
    Linux 下配合 Xvfb 虚拟显示，可在无桌面服务器上运行。
    """

    def __init__(self, data_dir: Optional[str] = None):
        self.data_dir = data_dir or DEFAULT_BASE_DATA_DIR
        self.proxy_url = _get_proxy_url()
        self._driver = None
        self._last_used = 0.0
        # 浏览器为单例资源，多工具并发调用时需串行化
        self._lock = threading.RLock()

        proxies = {"http": self.proxy_url, "https": self.proxy_url} if self.proxy_url else None
        if USE_CURL_CFFI:
            self.img_session = curl_requests.Session(impersonate="chrome124", proxies=proxies)
        else:
            self.img_session = curl_requests.Session()
            if proxies:
                self.img_session.proxies.update(proxies)

    # ── 浏览器会话管理 ──────────────────────────────────────────────────────
    def _ensure_driver(self):
        """惰性创建并复用 UC 浏览器；空闲超时后重建，避免会话老化被风控"""
        if self._driver is not None:
            if time.time() - self._last_used > BROWSER_IDLE_TIMEOUT:
                log.info("浏览器空闲超时，重建会话")
                self.close()
            else:
                return self._driver

        from seleniumbase import Driver

        driver_kwargs = {
            "uc": True,
            # 实测无头模式会被 PerimeterX 识别拦截（Windows 与 Linux 均复现），必须有头。
            # Linux 上配合 Xvfb 虚拟显示即可在无桌面服务器运行，见下方 USE_XVFB。
            "headless": False,
            "locale_code": "en-US",
        }
        proxy_hp = _proxy_host_port()
        if proxy_hp:
            driver_kwargs["proxy"] = proxy_hp

        if USE_XVFB and "xvfb" in inspect.signature(Driver).parameters:
            driver_kwargs["xvfb"] = True

        log.info(
            "正在启动 Walmart 采集浏览器（proxy=%s, xvfb=%s）...",
            proxy_hp or "无",
            driver_kwargs.get("xvfb", False),
        )
        self._driver = Driver(**driver_kwargs)
        self._last_used = time.time()
        return self._driver

    def close(self) -> None:
        """关闭常驻浏览器会话"""
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:
                pass
            self._driver = None

    @staticmethod
    def _looks_blocked(html: str) -> bool:
        """判断是否为 PerimeterX 拦截页"""
        if not html:
            return True
        head = html[:8000]
        return "Robot or human" in head or "px-captcha" in head

    def _fetch(self, url: str, settle: Optional[float] = None, fresh: bool = False) -> Optional[str]:
        """取回页面 HTML，自动处理 PerimeterX 拦截重试

        Args:
            url: 目标地址
            settle: 页面加载后的静置秒数（客户端渲染内容需要更长时间）
            fresh: 是否强制以新会话方式打开（首次访问建议为 True）
        """
        wait = PAGE_SETTLE_SECONDS if settle is None else settle

        with self._lock:
            driver = self._ensure_driver()
            html = ""
            for attempt in range(1, MAX_BLOCK_RETRIES + 1):
                try:
                    # 首次访问或重试时用 uc_open_with_reconnect，可显著提升过盾成功率
                    if fresh or attempt > 1 or not self._page_loaded():
                        driver.uc_open_with_reconnect(url, reconnect_time=8)
                    else:
                        driver.get(url)
                    time.sleep(wait)
                    html = driver.get_page_source()
                except Exception as e:
                    log.warning("[尝试 %d/%d] 页面加载异常: %s", attempt, MAX_BLOCK_RETRIES, e)
                    # 浏览器可能已崩溃，重建后再试
                    self.close()
                    driver = self._ensure_driver()
                    time.sleep(2)
                    continue

                if not self._looks_blocked(html):
                    self._last_used = time.time()
                    return html

                log.warning("[尝试 %d/%d] 被 PerimeterX 拦截: %s", attempt, MAX_BLOCK_RETRIES, url[:80])
                # 尝试处理长按验证，失败则退避后换新会话重试
                try:
                    driver.uc_gui_click_captcha()
                    time.sleep(4)
                    html = driver.get_page_source()
                    if not self._looks_blocked(html):
                        self._last_used = time.time()
                        return html
                except Exception:
                    pass

                time.sleep(3 + random.uniform(1, 3))
                if attempt >= 2:
                    # 连续被拦说明当前会话已被打上标记，重建浏览器换指纹
                    self.close()
                    driver = self._ensure_driver()

            log.error("请求失败（PerimeterX 拦截未能绕过）: %s", url)
            return None

    def _page_loaded(self) -> bool:
        """判断浏览器当前是否已有已加载页面"""
        try:
            return bool(self._driver and self._driver.get_current_url().startswith("http"))
        except Exception:
            return False

    def _wait_for_cards(self, min_count: int = 1, timeout: float = 16.0) -> str:
        """等待客户端渲染出商品卡片后返回最新 HTML（卖家店铺页的商品网格为 CSR）"""
        deadline = time.time() + timeout
        html = ""
        while time.time() < deadline:
            try:
                html = self._driver.get_page_source()
            except Exception:
                break
            if len(set(re.findall(r'/ip/[^"\']+?/\d+', html))) >= min_count:
                return html
            time.sleep(2)
        return html

    # ── 存储辅助 ────────────────────────────────────────────────────────────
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
        return _export_path(file_path)

    def _download_image(
        self,
        img_url: str,
        save_dir: str,
        file_name: Optional[str] = None,
    ) -> Optional[str]:
        """下载单个图片到指定目录并返回本地绝对路径"""
        if not img_url or not img_url.startswith("http"):
            return None
        try:
            os.makedirs(save_dir, exist_ok=True)
            if not file_name:
                ext = ".jpg"
                low = img_url.lower()
                for e in (".png", ".webp", ".gif"):
                    if e in low:
                        ext = e
                        break
                file_name = f"img_{abs(hash(img_url)) % 100000000}{ext}"

            local_path = os.path.join(save_dir, _sanitize_filename(file_name))
            if os.path.exists(local_path) and os.path.getsize(local_path) > 1024:
                return _export_path(local_path)

            img_headers = {
                "User-Agent": random.choice(USER_AGENTS),
                "Referer": BASE_URL + "/",
            }
            resp = self.img_session.get(img_url, headers=img_headers, timeout=DEFAULT_TIMEOUT)
            if resp.status_code == 200 and resp.content and len(resp.content) >= 1024:
                with open(local_path, "wb") as f:
                    f.write(resp.content)
                return _export_path(local_path)
        except Exception as e:
            log.warning("图片下载异常: %s, URL: %s", e, img_url[:60])
        return None

    def _download_batch(
        self,
        entries: List[Dict[str, Any]],
        img_dir: str,
        max_count: int,
        name_prefix: str,
        id_key: str = "item_id",
    ) -> None:
        """批量下载列表条目的预览图并回填 local_image 字段"""
        limit = len(entries) if max_count <= 0 else min(max_count, len(entries))
        for i in range(limit):
            e = entries[i]
            if e.get("image_url"):
                fname = f"{name_prefix}_{e.get(id_key) or i + 1}.jpg"
                e["local_image"] = self._download_image(e["image_url"], img_dir, fname)

    # ── 1. 关键词搜索 ────────────────────────────────────────────────────────
    def search(
        self,
        query: str,
        page: int = 1,
        sort_order: Optional[str] = None,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """关键词搜索 Walmart 商品列表

        Args:
            query: 搜索关键词，例如 "xijinping", "cat mug"
            page: 页码（默认为 1）
            sort_order: 排序方式（best_match, price_low, price_high, best_seller, rating_high, new）
            save_json: 是否将搜索结果保存为本地 JSON
            download_images: 是否自动下载搜索商品预览图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        query_cleaned = (query or "").strip()
        params = {"q": query_cleaned}
        if page > 1:
            params["page"] = str(page)
        if sort_order:
            params["sort"] = sort_order
        url = f"{BASE_URL}/search?" + urllib.parse.urlencode(params)

        log.info("--- 正在搜索 Walmart: query='%s', page=%d", query_cleaned, page)
        raw_html = self._fetch(url, fresh=(page == 1))
        if not raw_html:
            return {
                "query": query_cleaned,
                "page": page,
                "error": "Failed to retrieve search results from Walmart (blocked by PerimeterX)",
                "items": [],
            }

        init = _initial_data(raw_html)
        items = _parse_search_items(init)
        sr = init.get("searchResult") or {}
        pagination = sr.get("paginationV2") or {}

        base_dir = self._resolve_data_dir(save_dir)
        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        img_dir = os.path.join(
            base_dir, "images", f"search_{_sanitize_filename(query_cleaned)}_p{page}_{now_str}"
        )

        if download_images and items:
            self._download_batch(items, img_dir, max_download_images, "product")

        result = {
            "query": query_cleaned,
            "page": page,
            "sort_order": sort_order,
            "max_page": pagination.get("maxPage"),
            "total_items_on_page": len(items),
            "items": items,
            "storage": {
                "json_path": None,
                "images_dir": _export_path(img_dir) if download_images else None,
            },
        }

        if save_json:
            json_file = os.path.join(
                base_dir, "json", f"search_{_sanitize_filename(query_cleaned)}_p{page}_{now_str}.json"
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
        """获取 Walmart 单个商品的完整详情（含卖家资质、多图、规格与评论摘要）

        Args:
            product_url_or_id: 商品链接或 usItemId（例如 "348486332" 或 "https://www.walmart.com/ip/xxx/348486332"）
            save_json: 是否将商品详情保存为本地 JSON
            download_images: 是否下载该商品的全部主图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        raw_input = str(product_url_or_id).strip()
        if raw_input.startswith("http") or raw_input.startswith("/ip/"):
            url = _abs_url(raw_input)
            m = re.search(r"/ip/(?:[^/]+/)?(\d+)", url)
            item_id = m.group(1) if m else ""
        else:
            item_id = raw_input
            url = f"{BASE_URL}/ip/{item_id}"

        log.info("--- 正在获取 Walmart 商品详情: ID=%s", item_id)
        raw_html = self._fetch(url)
        if not raw_html:
            return {
                "item_id": item_id,
                "url": url,
                "error": "Failed to retrieve product details from Walmart (blocked by PerimeterX)",
            }

        init = _initial_data(raw_html)
        data = init.get("data") or {}
        p = data.get("product") or {}
        idml = data.get("idml") or {}
        reviews = data.get("reviews") or {}

        if not p:
            return {
                "item_id": item_id,
                "url": url,
                "error": "商品详情节点缺失，可能是无效商品 ID 或页面结构变更",
            }

        # 图片：allImages 为多角度主图集合
        image_info = p.get("imageInfo") or {}
        images: List[str] = []
        for img in image_info.get("allImages") or []:
            u = img.get("url") if isinstance(img, dict) else None
            if u and u not in images:
                images.append(u)
        if not images and image_info.get("thumbnailUrl"):
            images.append(image_info["thumbnailUrl"])

        # 分类面包屑
        category = p.get("category") or {}
        cat_path = " > ".join(
            [c.get("name", "") for c in (category.get("path") or []) if isinstance(c, dict) and c.get("name")]
        )

        # 规格参数
        specifications: Dict[str, Any] = {}
        for spec in idml.get("specifications") or []:
            if isinstance(spec, dict) and spec.get("name"):
                specifications[spec["name"]] = spec.get("value")

        highlights = []
        for h in idml.get("productHighlights") or []:
            if isinstance(h, dict):
                v = _clean_text(h.get("value") or h.get("name"))
                if v:
                    highlights.append(v)

        long_desc = idml.get("longDescription") or ""
        if long_desc:
            long_desc = _clean_text(BeautifulSoup(long_desc, "html.parser").get_text(" ")) or ""

        price = _pick_price(p.get("priceInfo"))

        result: Dict[str, Any] = {
            "item_id": str(p.get("usItemId") or item_id),
            "name": _clean_text(p.get("name")),
            "url": _abs_url(p.get("canonicalUrl")) or url,
            "brand": _clean_text(p.get("brand")),
            "model": _clean_text(p.get("model")),
            "product_type": _clean_text(p.get("type")),
            "category": cat_path,
            "short_description": _clean_text(
                BeautifulSoup(str(p.get("shortDescription") or ""), "html.parser").get_text(" ")
            ),
            "long_description": long_desc,
            "highlights": highlights,
            "specifications": specifications,
            "price": price["price"],
            "was_price": price["was_price"],
            "currency": price["currency"],
            "availability": _clean_text(p.get("availabilityStatus")),
            "rating": p.get("averageRating") or reviews.get("averageOverallRating"),
            "review_count": p.get("numberOfReviews") or reviews.get("totalReviewCount"),
            # 卖家资质：Walmart 详情页直接给出注册主体、评分与店铺入口
            "seller": {
                "seller_id": p.get("sellerId"),
                "catalog_seller_id": p.get("catalogSellerId"),
                "seller_display_name": _clean_text(p.get("sellerDisplayName")),
                "seller_registered_name": _clean_text(p.get("sellerName")),
                "seller_type": p.get("sellerType"),
                "seller_rating": p.get("sellerAverageRating"),
                "seller_review_count": p.get("sellerReviewCount"),
                "seller_logo_url": p.get("sellerLogoURL"),
                "seller_storefront_url": p.get("sellerStoreFrontURL"),
            },
            "images": images,
            "image_url": images[0] if images else None,
            "local_images": [],
            "storage": {
                "json_path": None,
                "images_dir": None,
            },
        }

        base_dir = self._resolve_data_dir(save_dir)
        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_id = result["item_id"] or "unknown"
        img_dir = os.path.join(base_dir, "images", f"product_{safe_id}_{now_str}")

        if download_images and images:
            limit = len(images) if max_download_images <= 0 else min(max_download_images, len(images))
            for i in range(limit):
                local_path = self._download_image(images[i], img_dir, f"product_{safe_id}_{i + 1}.jpg")
                if local_path:
                    result["local_images"].append(local_path)
            result["storage"]["images_dir"] = _export_path(img_dir)

        if save_json:
            json_file = os.path.join(base_dir, "json", f"product_{safe_id}_{now_str}.json")
            result["storage"]["json_path"] = self._save_json(result, json_file)

        return result

    # ── 3. 卖家/店铺信息提取 ────────────────────────────────────────────────
    def get_seller(
        self,
        seller_id_or_url: str,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取 Walmart 第三方卖家的店铺资质与在售商品

        店铺主页地址形如 /seller/{catalogSellerId}（数字 ID），可从商品详情的
        seller.catalog_seller_id 或 seller_storefront_url 取得。

        Args:
            seller_id_or_url: 数字卖家 ID 或店铺 URL（例如 "102575429" 或 "https://www.walmart.com/seller/102575429"）
            save_json: 是否将店铺信息保存为本地 JSON
            download_images: 是否下载店铺在售商品预览图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        raw_input = str(seller_id_or_url).strip().rstrip("/")
        m = re.search(r"/seller/(\d+)", raw_input)
        if m:
            seller_id = m.group(1)
        else:
            seller_id = re.sub(r"\D", "", raw_input)

        if not seller_id:
            return {
                "seller_id": raw_input,
                "error": "无法解析卖家 ID，请传入数字形式的 catalogSellerId 或 /seller/{id} 链接",
                "products": [],
            }

        url = f"{BASE_URL}/seller/{seller_id}"
        log.info("--- 正在获取 Walmart 卖家店铺: ID=%s", seller_id)
        raw_html = self._fetch(url, settle=5)
        if not raw_html:
            return {
                "seller_id": seller_id,
                "url": url,
                "error": "Failed to retrieve seller page from Walmart (blocked by PerimeterX)",
                "products": [],
            }

        init = _initial_data(raw_html)
        seller = init.get("seller") or {}
        if not seller:
            return {
                "seller_id": seller_id,
                "url": url,
                "error": "卖家节点缺失，可能是无效卖家 ID 或该卖家为 Walmart 自营",
                "products": [],
            }

        review_summary = ((seller.get("sellerReviews") or {}).get("reviewSummary")) or {}

        # 店铺商品网格为客户端渲染，等待渲染完成后从 DOM 提取
        with self._lock:
            rendered = self._wait_for_cards(min_count=1, timeout=16.0) or raw_html

        products: List[Dict[str, Any]] = []
        soup = BeautifulSoup(rendered, "html.parser")
        for card in soup.select("div[data-item-id]"):
            pid = card.get("data-item-id")
            if not pid or any(x["item_id"] == pid for x in products):
                continue

            a = card.find("a", href=lambda h: h and "/ip/" in str(h))
            img = card.find("img")
            text = re.sub(r"\s+", " ", card.get_text(" ")).strip()

            # 卡片文本里混有价格与促销语，优先取 aria-label 与图片 alt
            title = _clean_text(a.get("aria-label")) if a else None
            if not title and img and img.get("alt"):
                title = _clean_text(img.get("alt"))
            if not title and a:
                title = _clean_text(a.get_text())
            if title:
                title = _clean_text(re.sub(r"\s*\$[\d,]+\.?\d*", "", title))

            pm = re.search(r"current price \$([\d,]+\.?\d*)", text) or re.search(r"\$([\d,]+\.\d{2})", text)

            products.append({
                "item_id": pid,
                "title": title,
                "url": _abs_url(a.get("href")) if a else None,
                "image_url": (img.get("src") or img.get("data-src")) if img else None,
                "price": f"${pm.group(1)}" if pm else None,
                "currency": "USD",
                "local_image": None,
            })

        base_dir = self._resolve_data_dir(save_dir)
        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        img_dir = os.path.join(base_dir, "images", f"seller_{seller_id}_{now_str}")

        if download_images and products:
            self._download_batch(products, img_dir, max_download_images, "product")

        result = {
            "seller_id": seller.get("catalogSellerId") or seller_id,
            "internal_seller_id": seller.get("sellerId"),
            "url": url,
            "display_name": _clean_text(seller.get("sellerDisplayName")),
            # 工商注册主体名称，与展示名常常不同，是判断卖家实际归属地的关键字段
            "registered_name": _clean_text(seller.get("sellerName")),
            "seller_type": seller.get("sellerType"),
            "about": _clean_text(seller.get("sellerAboutUs")),
            "contact": {
                "email": seller.get("sellerEmail"),
                "phone": seller.get("sellerPhone"),
                "country_code": seller.get("countryCode"),
            },
            "address": {
                "address1": seller.get("address1"),
                "address2": seller.get("address2"),
                "city": seller.get("city"),
                "state": seller.get("state"),
                "postal_code": seller.get("postalCode"),
                "country": seller.get("country"),
            },
            "rating": review_summary.get("averageOverallRating"),
            "review_count": review_summary.get("totalReviewCount"),
            "logo_url": seller.get("sellerLogoURL"),
            "banner_url": seller.get("sellerBannerURL"),
            "status": seller.get("deactivationStatus"),
            "total_products_on_page": len(products),
            "products": products,
            "storage": {
                "json_path": None,
                "images_dir": _export_path(img_dir) if download_images else None,
            },
        }

        if save_json:
            json_file = os.path.join(base_dir, "json", f"seller_{seller_id}_{now_str}.json")
            result["storage"]["json_path"] = self._save_json(result, json_file)

        return result

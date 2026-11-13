import json
import os
import re
import socket
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup
from curl_cffi import requests
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

BASE_URL = "https://www.teepublic.com"
DEFAULT_TIMEOUT = 20

# 默认存储基础目录：优先读取环境变量 TEEPUBLIC_DATA_DIR，默认为项目内部 data 目录
DEFAULT_BASE_DATA_DIR = os.getenv("TEEPUBLIC_DATA_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data"
)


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
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.4 Safari/605.1.15"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }


def _clean_text(val: Any) -> Optional[str]:
    """清理字符串中的空白符"""
    if val is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(val)).strip()
    return cleaned or None


def _sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符"""
    return re.sub(r'[\\/*?:"<>|]', "_", str(name)).strip()


class TeePublicClient:
    """TeePublic 数据采集与本地存储客户端（基于 curl_cffi Safari 指纹与过盾会话）"""

    def __init__(self, data_dir: Optional[str] = None):
        self.proxies = _get_proxies()
        self.session = requests.Session(
            impersonate="safari15_5",
            proxies=self.proxies,
            headers=_get_headers(),
        )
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

    def _download_image(self, img_url: str, save_dir: str, file_name: Optional[str] = None) -> Optional[str]:
        """下载单个图片到指定目录并返回本地绝对路径"""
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
                file_name = f"img_{abs(hash(img_url)) % 100000000}{ext}"

            clean_name = _sanitize_filename(file_name)
            local_path = os.path.join(save_dir, clean_name)

            # 若已存在且有效则跳过重复下载
            if os.path.exists(local_path) and os.path.getsize(local_path) > 0:
                return local_path

            resp = self.session.get(img_url, timeout=DEFAULT_TIMEOUT)
            if resp.status_code == 200 and resp.content:
                with open(local_path, "wb") as f:
                    f.write(resp.content)
                return local_path
        except Exception:
            pass
        return None

    def search(
        self,
        query: str,
        page: int = 1,
        sort_order: Optional[str] = "popular",
        category: Optional[str] = None,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """关键词搜索 TeePublic 商品列表

        Args:
            query: 搜索关键词
            page: 页码（默认为 1）
            sort_order: 排序方式 (popular, newest, relevant)
            category: 品类 (例如: t-shirts, stickers, mugs, hoodies, posters)
            save_json: 是否保存为本地 JSON
            download_images: 是否自动下载预览图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        query_cleaned = query.strip() if query else ""
        cat_path = (category.strip().lower() if category else "t-shirts").strip("/")
        
        # 构造搜索 URL
        params = {"query": query_cleaned, "page": page}
        if sort_order and sort_order != "popular":
            params["sort"] = sort_order

        url = f"{BASE_URL}/{cat_path}?{urllib.parse.urlencode(params)}"

        resp = self.session.get(url, timeout=DEFAULT_TIMEOUT)
        if resp.status_code != 200:
            return {
                "query": query_cleaned,
                "page": page,
                "error": f"HTTP request failed with status code {resp.status_code}",
                "items": [],
            }

        soup = BeautifulSoup(resp.text, "html.parser")
        items: List[Dict[str, Any]] = []
        # 同一设计会被外层卡片与内层元素重复命中，按 design_id 去重并保留信息最全的一条
        seen_index: Dict[str, int] = {}

        # 查找商品卡片
        cards = soup.select(".tp-design-tile, [data-design-id], .design-tile")
        for card in cards:
            design_id = card.get("data-design-id") or card.get("data-id")
            designer_id = card.get("data-designer-id")
            designer_name = card.get("data-gtm-designer-name")
            title = card.get("data-gtm-design-title")
            price = card.get("data-gtm-price") or card.get("data-price")
            currency = card.get("data-currency-code") or "USD"
            rel_url = card.get("data-url")
            primary_tag = card.get("data-gtm-primary-tag")

            # 提取卡片内真实商品图片链接（排除收藏爱心等图标）
            img_tag = card.find("img", class_=lambda c: c and "image" in str(c))
            if not img_tag:
                img_tag = card.find("img", src=lambda s: s and "images.teepublic.com" in str(s))
            if not img_tag:
                # 排除 svg 和 图标
                img_tag = card.find("img", src=lambda s: s and not s.endswith(".svg") and "teepublicon" not in s)

            img_url = None
            if img_tag:
                img_url = img_tag.get("src") or img_tag.get("data-src") or img_tag.get("data-original")

            # 兜底提取标题与商品链接
            if not rel_url:
                link_tag = card.find("a", href=lambda h: h and ("/t-shirt/" in h or "/designs/" in h))
                if link_tag:
                    rel_url = link_tag.get("href")
            
            full_url = urllib.parse.urljoin(BASE_URL, rel_url) if rel_url else None

            if not title and img_tag:
                title = img_tag.get("alt")

            item_data = {
                "design_id": design_id,
                "designer_id": designer_id,
                "title": _clean_text(title),
                "designer_name": _clean_text(designer_name),
                "price": float(price) if price and str(price).replace(".", "", 1).isdigit() else price,
                "currency": currency,
                "url": full_url,
                "image_url": img_url,
                "primary_tag": primary_tag,
                "artist_store_url": (
                    f"{BASE_URL}/user/{re.sub(r'\\s+', '', designer_name.lower())}"
                    if designer_name
                    else None
                ),
            }

            key = str(design_id) if design_id else ""
            if key and key in seen_index:
                # 已存在同一设计，仅当新条目字段更完整时才替换
                prev = items[seen_index[key]]
                filled_prev = sum(1 for v in prev.values() if v not in (None, ""))
                filled_new = sum(1 for v in item_data.values() if v not in (None, ""))
                if filled_new > filled_prev:
                    items[seen_index[key]] = item_data
                continue

            if key:
                seen_index[key] = len(items)
            items.append(item_data)

        # 图片自动下载处理
        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized_query = _sanitize_filename(query_cleaned or "all")

        if download_images and items:
            images_dir = os.path.join(target_dir, "images", f"search_{sanitized_query}_{timestamp}")
            download_limit = max_download_images if max_download_images > 0 else len(items)
            for item in items[:download_limit]:
                img_url = item.get("image_url")
                if img_url:
                    img_name = f"{item.get('design_id') or 'item'}_{_sanitize_filename(item.get('title') or '')[:30]}.jpg"
                    local_img = self._download_image(img_url, images_dir, file_name=img_name)
                    item["local_image_path"] = local_img

        result = {
            "query": query_cleaned,
            "category": cat_path,
            "page": page,
            "returned": len(items),
            "items": items,
        }

        # 格式化 JSON 存储
        if save_json:
            json_file = os.path.join(target_dir, "json", f"search_{sanitized_query}_p{page}_{timestamp}.json")
            saved_path = self._save_json(result, json_file)
            result["saved_json_path"] = saved_path

        return result

    def get_details(
        self,
        product_url_or_id: str,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取商品详细信息（含 Schema.org 结构化数据、dataLayer 属性与全套多角度商品图）

        Args:
            product_url_or_id: 商品完整 URL 或 design_id (例如: 7943191 或 https://www.teepublic.com/t-shirt/7943191-cyberpunk)
            save_json: 是否保存为本地 JSON
            download_images: 是否自动下载高清图片
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        raw_input = str(product_url_or_id).strip()
        if raw_input.isdigit():
            target_url = f"{BASE_URL}/t-shirt/{raw_input}"
            design_id_hint = raw_input
        elif raw_input.startswith("http"):
            target_url = raw_input
            id_match = re.search(r"/(\d+)", raw_input)
            design_id_hint = id_match.group(1) if id_match else None
        elif raw_input.startswith("/"):
            target_url = urllib.parse.urljoin(BASE_URL, raw_input)
            id_match = re.search(r"/(\d+)", raw_input)
            design_id_hint = id_match.group(1) if id_match else None
        else:
            target_url = f"{BASE_URL}/t-shirt/{raw_input}"
            id_match = re.search(r"(\d+)", raw_input)
            design_id_hint = id_match.group(1) if id_match else None

        resp = self.session.get(target_url, timeout=DEFAULT_TIMEOUT)
        if resp.status_code != 200:
            return {
                "error": f"Failed to fetch product page, HTTP status: {resp.status_code}",
                "url": target_url,
            }

        soup = BeautifulSoup(resp.text, "html.parser")
        
        # 1. 尝试解析 Schema.org Product
        product_json_ld = {}
        for s in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(s.string.strip()) if s.string else {}
                if data.get("@type") == "Product":
                    product_json_ld = data
                    break
            except Exception:
                pass

        # 2. 尝试从 dataLayer 中提取设计信息
        data_layer_design = {}
        for s in soup.find_all("script"):
            if s.string and "dataLayer.push" in s.string and "design__design_id" in s.string:
                for line in s.string.splitlines():
                    if "design__design_id" in line:
                        try:
                            # 提取 push 内的 json
                            match = re.search(r"dataLayer\.push\((\{.*?\})\)", line)
                            if match:
                                data_layer_design = json.loads(match.group(1))
                                break
                        except Exception:
                            pass

        # 3. 汇总商品元数据
        design_id = (
            data_layer_design.get("design__design_id")
            or design_id_hint
            or product_json_ld.get("sku")
        )
        title = (
            data_layer_design.get("design__design_title")
            or product_json_ld.get("name")
            or (soup.find("title").text if soup.find("title") else None)
        )
        designer_name = data_layer_design.get("design__designer_name")
        designer_id = data_layer_design.get("design__owner_id")

        # 尝试从页面 DOM 中提取真实的 artist store 链接与 slug（避免因展示名带空格或别名导致主页 URL 错误）
        artist_store_url = None
        artist_slug = None
        user_a = soup.find("a", href=lambda h: h and h.startswith("/user/"))
        if user_a:
            raw_href = user_a.get("href")
            artist_slug = raw_href.replace("/user/", "").split("?")[0].strip("/")
            artist_store_url = urllib.parse.urljoin(BASE_URL, f"/user/{artist_slug}")
            if not designer_name and user_a.text.strip():
                designer_name = user_a.text.strip()

        if not artist_store_url and designer_name:
            fallback_slug = re.sub(r"\s+", "", str(designer_name).lower())
            artist_slug = fallback_slug
            artist_store_url = f"{BASE_URL}/user/{fallback_slug}"

        price = (
            data_layer_design.get("design__price")
            or (product_json_ld.get("offers", {}).get("price") if isinstance(product_json_ld.get("offers"), dict) else None)
        )
        currency = (
            data_layer_design.get("design__currency_iso")
            or (product_json_ld.get("offers", {}).get("priceCurrency") if isinstance(product_json_ld.get("offers"), dict) else "USD")
        )
        description = product_json_ld.get("description")
        category = (
            data_layer_design.get("design__canvas")
            or product_json_ld.get("category")
        )
        primary_tag = data_layer_design.get("design__primary_tag")
        main_mock_image = data_layer_design.get("design__mock_image") or (
            product_json_ld.get("image", {}).get("url") if isinstance(product_json_ld.get("image"), dict) else None
        )

        # 4. 调用 TeePublic 内部商品多款式图片 API 获取全套清晰预览图
        all_images: List[Dict[str, str]] = []
        if main_mock_image:
            all_images.append({"url": main_mock_image, "type": "main_mockup"})

        if design_id:
            try:
                canvas_id = data_layer_design.get("design__canvas_id") or 1
                img_api_url = f"{BASE_URL}/designs/{design_id}/canvas/{canvas_id}/product_images"
                r_img = self.session.get(img_api_url, timeout=10)
                if r_img.status_code == 200:
                    img_data = r_img.json()
                    for group in img_data.get("images", []):
                        for sub_img in group.get("images", []):
                            i_url = sub_img.get("url")
                            if i_url and not any(x["url"] == i_url for x in all_images):
                                all_images.append({
                                    "url": i_url,
                                    "type": sub_img.get("type", "mockup"),
                                    "is_default": sub_img.get("is_default", False),
                                })
            except Exception:
                pass

        details = {
            "design_id": design_id,
            "designer_id": designer_id,
            "title": _clean_text(title),
            "description": _clean_text(description),
            "designer_name": _clean_text(designer_name),
            "artist_slug": artist_slug,
            "artist_store_url": artist_store_url,
            "price": float(price) if price and str(price).replace(".", "", 1).isdigit() else price,
            "currency": currency,
            "category": category,
            "primary_tag": primary_tag,
            "url": target_url,
            "main_image": main_mock_image,
            "total_images_found": len(all_images),
            "images": all_images,
        }

        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized_id = _sanitize_filename(str(design_id or "product"))

        # 图片下载处理
        if download_images and all_images:
            images_dir = os.path.join(target_dir, "images", f"product_{sanitized_id}_{timestamp}")
            download_limit = max_download_images if max_download_images > 0 else len(all_images)
            for idx, img_info in enumerate(all_images[:download_limit]):
                img_url = img_info.get("url")
                if img_url:
                    img_name = f"product_{sanitized_id}_{idx + 1}.jpg"
                    local_img = self._download_image(img_url, images_dir, file_name=img_name)
                    img_info["local_path"] = local_img

        # 格式化 JSON 存储
        if save_json:
            json_file = os.path.join(target_dir, "json", f"product_{sanitized_id}_{timestamp}.json")
            saved_path = self._save_json(details, json_file)
            details["saved_json_path"] = saved_path

        return details

    def get_artist(
        self,
        artist_name_or_url: str,
        page: int = 1,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取卖家/艺术家店铺信息及设计作品列表

        Args:
            artist_name_or_url: 艺术家用户名、主页 Slug 或店铺 URL (例如: kohtart, vincent021, stevenrhodes, 或 https://www.teepublic.com/user/wytrab8)
            page: 店铺设计列表页码（默认为 1）
            save_json: 是否保存为本地 JSON
            download_images: 是否自动下载作品预览图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        raw_name = str(artist_name_or_url).strip().rstrip("/")
        if "/user/" in raw_name:
            extracted = raw_name.split("/user/")[-1].split("?")[0].strip("/")
            extracted = urllib.parse.unquote(extracted)
        else:
            extracted = raw_name.split("/")[-1].split("?")[0].strip("/")
            extracted = urllib.parse.unquote(extracted)

        # 构造备选 slug 尝试（应对可能带空格或大小写不一致的输入）
        candidates = []
        for c in [
            extracted,
            extracted.replace(" ", ""),
            extracted.replace(" ", "-").lower(),
            extracted.lower(),
        ]:
            if c and c not in candidates:
                candidates.append(c)

        valid_resp = None
        target_username = extracted
        for c in candidates:
            target_url = f"{BASE_URL}/user/{urllib.parse.quote(c)}?page={page}"
            resp = self.session.get(target_url, timeout=DEFAULT_TIMEOUT, allow_redirects=True)
            # 严格检查：必须状态码为 200 且最终重定向的 URL 仍属于 /user/ 店铺页面（防止 302 重定向到 /featured-designers 默认页）
            if resp.status_code == 200 and "/user/" in resp.url and not resp.url.endswith("/featured-designers"):
                valid_resp = resp
                target_username = resp.url.split("/user/")[-1].split("?")[0].strip("/")
                break

        if not valid_resp:
            return {
                "artist_name": raw_name,
                "error": f"Artist store '{raw_name}' not found on TeePublic. If the artist uses an alias or display name with spaces, please retrieve the exact artist_slug/artist_store_url from the product details page.",
                "designs": [],
            }

        soup = BeautifulSoup(valid_resp.text, "html.parser")

        # 提取头像与背景图
        avatar_url = None
        banner_url = None
        for img in soup.find_all("img", src=True):
            src = img["src"]
            if "avatar" in src and not avatar_url:
                avatar_url = src
            elif "banner" in src and not banner_url:
                banner_url = src

        # 提取店铺作品卡片列表
        designs: List[Dict[str, Any]] = []
        cards = soup.select(".tp-design-tile, [data-design-id], .design-tile")
        for card in cards:
            design_id = card.get("data-design-id") or card.get("data-id")
            title = card.get("data-gtm-design-title")
            price = card.get("data-gtm-price") or card.get("data-price")
            currency = card.get("data-currency-code") or "USD"
            rel_url = card.get("data-url")
            # 提取卡片内真实商品图片链接（排除收藏爱心等图标）
            img_tag = card.find("img", class_=lambda c: c and "image" in str(c))
            if not img_tag:
                img_tag = card.find("img", src=lambda s: s and "images.teepublic.com" in str(s))
            if not img_tag:
                img_tag = card.find("img", src=lambda s: s and not s.endswith(".svg") and "teepublicon" not in s)

            img_url = img_tag.get("src") or img_tag.get("data-src") if img_tag else None

            if not rel_url:
                link_tag = card.find("a", href=lambda h: h and ("/t-shirt/" in h or "/designs/" in h))
                if link_tag:
                    rel_url = link_tag.get("href")

            full_url = urllib.parse.urljoin(BASE_URL, rel_url) if rel_url else None
            designs.append({
                "design_id": design_id,
                "title": _clean_text(title),
                "price": float(price) if price and str(price).replace(".", "", 1).isdigit() else price,
                "currency": currency,
                "url": full_url,
                "image_url": img_url,
            })

        # 检查是否还有下一页
        has_next_page = bool(soup.select(".pagination .next, a[rel='next']"))

        artist_info = {
            "username": target_username,
            "store_url": f"{BASE_URL}/user/{target_username}",
            "avatar_url": avatar_url,
            "banner_url": banner_url,
            "page": page,
            "has_next_page": has_next_page,
            "returned_designs": len(designs),
            "designs": designs,
        }

        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized_user = _sanitize_filename(target_username)

        # 作品图片自动下载
        if download_images and designs:
            images_dir = os.path.join(target_dir, "images", f"artist_{sanitized_user}_{timestamp}")
            download_limit = max_download_images if max_download_images > 0 else len(designs)
            for d in designs[:download_limit]:
                img_url = d.get("image_url")
                if img_url:
                    img_name = f"{d.get('design_id') or 'item'}_{_sanitize_filename(d.get('title') or '')[:30]}.jpg"
                    local_img = self._download_image(img_url, images_dir, file_name=img_name)
                    d["local_image_path"] = local_img

        # 格式化 JSON 存储
        if save_json:
            json_file = os.path.join(target_dir, "json", f"artist_{sanitized_user}_{timestamp}.json")
            saved_path = self._save_json(artist_info, json_file)
            artist_info["saved_json_path"] = saved_path

        return artist_info

import json
import os
import re
import sys
import time
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup
from curl_cffi import requests
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

BASE_URL = "https://www.redbubble.com"
DEFAULT_TIMEOUT = 30

# Cloudflare 过盾状态缓存（cf_clearance 与配套 UA），与本模块同目录
CF_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cf_state.json")
# 是否允许在被盾拦截时自动唤起浏览器过盾（设为 0 可禁用，用于无桌面环境）
CF_SOLVE_ENABLED = str(os.getenv("REDBUBBLE_CF_SOLVE", "1")).strip().lower() not in ("0", "false", "no")
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)

# 默认存储基础目录：优先读取环境变量 REDBUBBLE_DATA_DIR，默认为项目内部 data 目录
DEFAULT_BASE_DATA_DIR = os.getenv("REDBUBBLE_DATA_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data"
)

# 预编译正则：解析商品详情 URL 中的品类、作者与作品 ID
# 例如: /i/sticker/Meowy-Christmas-Orange-Cat-by-MYCatStuff/183201997/7sgk
PDP_URL_PATTERN = re.compile(r"/i/([^/]+)/([^/]+?)(?:-by-([^/]+))?/(\d+)/[a-z0-9]+", re.IGNORECASE)


def _get_proxies() -> Optional[Dict[str, str]]:
    """获取代理配置"""
    http_proxy = os.getenv("HTTP_PROXY") or os.getenv("http_proxy")
    https_proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy") or os.getenv("ALL_PROXY")
    proxies = {}
    if http_proxy:
        proxies["http"] = http_proxy
    if https_proxy:
        proxies["https"] = https_proxy
    return proxies or None


def _get_headers(user_agent: Optional[str] = None) -> Dict[str, str]:
    """生成标准浏览器请求头（UA 需与过盾时使用的浏览器保持一致）"""
    return {
        "User-Agent": user_agent or DEFAULT_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }


def _load_cf_state() -> Dict[str, Any]:
    """读取本地缓存的 Cloudflare 过盾状态"""
    try:
        with open(CF_STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
        if isinstance(state, dict) and state.get("cookies"):
            return state
    except Exception:
        pass
    return {}


def _save_cf_state(cookies: Dict[str, str], user_agent: str) -> None:
    """持久化 Cloudflare 过盾状态，供后续请求复用"""
    try:
        with open(CF_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {"cookies": cookies, "user_agent": user_agent, "saved_at": time.time()},
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception as e:
        print(f"[Redbubble] 过盾状态保存失败: {e}", file=sys.stderr)


def _proxy_host_port() -> Optional[str]:
    """把代理 URL 转换为 SeleniumBase 需要的 host:port 形式"""
    proxies = _get_proxies() or {}
    raw = proxies.get("https") or proxies.get("http") or ""
    if not raw:
        return None
    return raw.split("://")[-1].strip("/") or None


def _parse_url_info(url: str) -> Dict[str, Optional[str]]:
    """从详情页 URL 提取 medium、artist 与 workId"""
    if not url:
        return {"medium": None, "artist": None, "work_id": None}
    match = PDP_URL_PATTERN.search(url)
    if not match:
        return {"medium": None, "artist": None, "work_id": None}
    return {
        "medium": match.group(1),
        "artist": match.group(3),
        "work_id": match.group(4),
    }


def _clean_text(val: Any) -> Optional[str]:
    if val is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(val)).strip()
    return cleaned or None


def _sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符"""
    return re.sub(r'[\\/*?:"<>|]', "_", name).strip()


class RedbubbleClient:
    """Redbubble 数据采集与本地存储客户端

    Redbubble 全站启用了 Cloudflare 托管挑战（Just a moment / Turnstile），
    纯 TLS 指纹已无法通过。策略为：优先用缓存的 cf_clearance 走 curl_cffi 直连，
    仅在被挑战拦截时才唤起一次 UC 浏览器过盾并回写缓存。
    """

    def __init__(self, data_dir: Optional[str] = None):
        self.proxies = _get_proxies()
        self.data_dir = data_dir or DEFAULT_BASE_DATA_DIR
        self._build_session()

    def _build_session(self) -> None:
        """基于本地缓存的过盾状态构建 curl_cffi 会话"""
        state = _load_cf_state()
        self.cf_cookies = state.get("cookies") or {}
        self.user_agent = state.get("user_agent") or DEFAULT_UA

        headers = _get_headers(self.user_agent)
        if self.cf_cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cf_cookies.items())

        self.session = requests.Session(
            impersonate="chrome124",
            proxies=self.proxies,
            headers=headers,
        )

    @staticmethod
    def _looks_blocked(resp: Any) -> bool:
        """判断响应是否为 Cloudflare 挑战页"""
        if resp is None:
            return True
        if resp.status_code in (403, 503):
            return True
        head = (resp.text or "")[:4000]
        return "Just a moment" in head or "cf-browser-verification" in head

    def _solve_challenge(self) -> bool:
        """唤起 UC 浏览器过 Cloudflare 挑战，成功后缓存 cookie 与 UA"""
        if not CF_SOLVE_ENABLED:
            return False
        try:
            from seleniumbase import Driver
        except ImportError:
            print("[Redbubble] 需要 seleniumbase 才能自动过盾: pip install seleniumbase", file=sys.stderr)
            return False

        seed_url = f"{BASE_URL}/shop/cat?sortOrder=trending"
        driver = None
        try:
            driver_kwargs = {"uc": True, "headless": False, "locale_code": "en-US"}
            proxy_hp = _proxy_host_port()
            if proxy_hp:
                driver_kwargs["proxy"] = proxy_hp
            driver = Driver(**driver_kwargs)
            driver.uc_open_with_reconnect(seed_url, reconnect_time=6)

            solved = False
            for _ in range(5):
                html = driver.get_page_source()
                if PDP_URL_PATTERN.search(html):
                    solved = True
                    break
                cookies_now = {c["name"]: c["value"] for c in driver.get_cookies()}
                if "cf_clearance" in cookies_now:
                    # 已拿到通行证，重载一次即可获得真实内容
                    driver.uc_open_with_reconnect(seed_url, reconnect_time=5)
                else:
                    try:
                        driver.uc_gui_click_captcha()
                    except Exception:
                        pass
                time.sleep(4)

            cookies = {c["name"]: c["value"] for c in driver.get_cookies()}
            user_agent = driver.execute_script("return navigator.userAgent")
            if "cf_clearance" not in cookies:
                print("[Redbubble] 过盾失败：未获得 cf_clearance", file=sys.stderr)
                return False

            _save_cf_state(cookies, user_agent)
            self._build_session()
            return solved or True
        except Exception as e:
            print(f"[Redbubble] 过盾过程异常: {type(e).__name__}: {e}", file=sys.stderr)
            return False
        finally:
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass

    def _request(self, url: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """带 Cloudflare 自动过盾的 GET 请求"""
        resp = None
        try:
            resp = self.session.get(url, params=params, timeout=DEFAULT_TIMEOUT)
        except Exception as e:
            print(f"[Redbubble] 请求异常，尝试过盾后重试: {e}", file=sys.stderr)

        if not self._looks_blocked(resp):
            return resp

        # 被盾拦截：过盾后重试一次
        if self._solve_challenge():
            resp = self.session.get(url, params=params, timeout=DEFAULT_TIMEOUT)

        if self._looks_blocked(resp):
            status = resp.status_code if resp is not None else "无响应"
            raise RuntimeError(
                f"Redbubble 请求被 Cloudflare 拦截（状态 {status}）。"
                "可稍后重试；若运行环境无桌面无法唤起浏览器过盾，请改用 Firecrawl 通道采集。"
            )
        return resp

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
                # 生成唯一且具辨识度的文件名
                file_name = f"img_{abs(hash(img_url)) % 100000000}{ext}"
            
            clean_name = _sanitize_filename(file_name)
            local_path = os.path.join(save_dir, clean_name)
            
            # 若已存在则跳过重复下载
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
        sort_order: Optional[str] = "trending",
        category: Optional[str] = None,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """关键词搜索商品列表"""
        query_cleaned = query.strip()
        encoded_query = urllib.parse.quote(query_cleaned, safe="")
        url = f"{BASE_URL}/shop/{encoded_query}"

        params = {}
        if page > 1:
            params["page"] = page
        if sort_order:
            params["sortOrder"] = sort_order
        if category:
            params["category"] = category

        try:
            resp = self._request(url, params=params)
        except Exception as e:
            raise RuntimeError(f"搜索 Redbubble 请求失败: {str(e)}")

        soup = BeautifulSoup(resp.text, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        
        items = []
        total_results = None
        
        if script and script.string:
            try:
                data = json.loads(script.string)
                page_props = data.get("props", {}).get("pageProps", {})
                results = page_props.get("results", [])
                total_results = page_props.get("pagination", {}).get("totalResults")
                
                for row in results:
                    inv = row.get("inventoryItem", {}) if isinstance(row, dict) else {}
                    if not inv:
                        continue
                    work = inv.get("work", {}) or {}
                    pdp_url = inv.get("productPageUrl") or inv.get("productPageUrls", {}).get("url") or ""
                    
                    url_info = _parse_url_info(pdp_url)
                    work_id = (
                        str(inv.get("workId"))
                        if inv.get("workId") is not None
                        else str(work.get("id") or url_info.get("work_id") or "")
                    )
                    artist = work.get("artistUsername") or url_info.get("artist")
                    
                    price_info = inv.get("price", {}) or {}
                    amount = price_info.get("amount")
                    currency = price_info.get("currency", "USD")
                    discount = price_info.get("discount", {}) or {}
                    discount_amount = discount.get("amount") if isinstance(discount, dict) else None
                    
                    previews = inv.get("previewSet", {}).get("previews") or []
                    image_url = previews[0].get("url") if previews else None
                    
                    items.append({
                        "work_id": work_id,
                        "title": _clean_text(work.get("title")),
                        "artist": artist,
                        "artist_url": f"{BASE_URL}/people/{artist}/shop" if artist else None,
                        "medium": url_info.get("medium"),
                        "price": discount_amount if discount_amount is not None else amount,
                        "original_price": amount if discount_amount is not None else None,
                        "currency": currency,
                        "image_url": image_url,
                        "url": pdp_url if pdp_url.startswith("http") else f"{BASE_URL}{pdp_url}",
                    })
            except Exception:
                pass

        # 降级模式
        if not items:
            for a in soup.select('a[href*="/i/"]'):
                href = a.get("href", "")
                url_info = _parse_url_info(href)
                wid = url_info.get("work_id")
                if not wid:
                    continue
                abs_url = href if href.startswith("http") else f"{BASE_URL}{href}"
                card = a.find_parent("div")
                if not card:
                    continue
                title_elem = card.select_one("h3, h2, span[aria-label]")
                title = _clean_text(title_elem.get_text() if title_elem else a.get("aria-label"))
                img_elem = card.select_one("img")
                img_url = img_elem.get("src") if img_elem else None
                
                items.append({
                    "work_id": wid,
                    "title": title or "",
                    "artist": url_info.get("artist"),
                    "artist_url": f"{BASE_URL}/people/{url_info.get('artist')}/shop" if url_info.get("artist") else None,
                    "medium": url_info.get("medium"),
                    "price": None,
                    "original_price": None,
                    "currency": "USD",
                    "image_url": img_url,
                    "url": abs_url,
                })

        # 图片自动下载处理（受 max_download_images 限制，防止单次请求阻塞太久）
        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized_query = _sanitize_filename(query_cleaned)
        
        if download_images:
            images_dir = os.path.join(target_dir, "images", f"search_{sanitized_query}_{timestamp}")
            download_limit = max_download_images if max_download_images > 0 else len(items)
            for idx, item in enumerate(items[:download_limit]):
                img_url = item.get("image_url")
                if img_url:
                    img_name = f"{item.get('work_id') or 'item'}_{_sanitize_filename(item.get('title') or '')[:30]}.jpg"
                    local_img = self._download_image(img_url, images_dir, file_name=img_name)
                    item["local_image_path"] = local_img

        result = {
            "query": query_cleaned,
            "page": page,
            "total_results": total_results or len(items),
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
        url: str,
        save_json: bool = False,
        download_images: bool = False,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """根据商品详情页 URL 或 workId 抓取完整商品详情与卖家信息"""
        target_url = url.strip()
        if not target_url.startswith("http"):
            if target_url.isdigit():
                target_url = f"{BASE_URL}/i/sticker/item-by-artist/{target_url}/7sgk"
            else:
                target_url = f"{BASE_URL}{target_url}"

        try:
            resp = self._request(target_url)
        except Exception as e:
            raise RuntimeError(f"获取 Redbubble 商品详情失败: {str(e)}")

        soup = BeautifulSoup(resp.text, "html.parser")
        url_info = _parse_url_info(target_url)

        product_data: Dict[str, Any] = {
            "url": target_url,
            "work_id": url_info.get("work_id"),
            "artist": url_info.get("artist"),
            "artist_url": f"{BASE_URL}/people/{url_info.get('artist')}/shop" if url_info.get("artist") else None,
            "medium": url_info.get("medium"),
        }

        # 1. 解析 application/ld+json (Schema.org Product)
        for s in soup.find_all("script", type="application/ld+json"):
            if not s.string:
                continue
            try:
                ld = json.loads(s.string)
                nodes = ld if isinstance(ld, list) else [ld]
                for node in nodes:
                    if not isinstance(node, dict):
                        continue
                    if node.get("@type") == "Product":
                        product_data["title"] = _clean_text(node.get("name"))
                        product_data["description"] = _clean_text(node.get("description"))
                        
                        imgs = node.get("image", [])
                        if isinstance(imgs, str):
                            product_data["images"] = [imgs]
                        elif isinstance(imgs, list):
                            product_data["images"] = [str(x) for x in imgs if x]

                        offers = node.get("offers")
                        if isinstance(offers, list) and offers:
                            offer = offers[0] if isinstance(offers[0], dict) else {}
                        elif isinstance(offers, dict):
                            offer = offers
                        else:
                            offer = {}

                        product_data["price"] = offer.get("price")
                        product_data["currency"] = offer.get("priceCurrency")
                        product_data["availability"] = offer.get("availability")
                        product_data["condition"] = offer.get("itemCondition")
                        product_data["return_policy"] = offer.get("hasMerchantReturnPolicy")
                        
                        rating = node.get("aggregateRating")
                        if isinstance(rating, dict):
                            product_data["rating"] = rating.get("ratingValue")
                            product_data["review_count"] = rating.get("ratingCount") or rating.get("reviewCount")
                        break
            except Exception:
                pass

        if not product_data.get("title"):
            title_tag = soup.find("title")
            product_data["title"] = _clean_text(title_tag.get_text()) if title_tag else ""

        # 下载商品图片
        target_dir = self._resolve_data_dir(save_dir)
        wid = product_data.get("work_id") or "work"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if download_images and product_data.get("images"):
            product_img_dir = os.path.join(target_dir, "images", f"product_{wid}_{timestamp}")
            local_images = []
            for idx, img_link in enumerate(product_data["images"]):
                fname = f"product_{wid}_{idx+1}.jpg"
                lp = self._download_image(img_link, product_img_dir, file_name=fname)
                if lp:
                    local_images.append(lp)
            product_data["local_image_paths"] = local_images

        # 保存格式化 JSON
        if save_json:
            json_file = os.path.join(target_dir, "json", f"product_{wid}_{timestamp}.json")
            saved_path = self._save_json(product_data, json_file)
            product_data["saved_json_path"] = saved_path

        return product_data

    def get_artist(
        self,
        artist_username: str,
        save_json: bool = False,
        download_images: bool = False,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取卖家/创作者的主页设计列表与公开信息"""
        clean_user = artist_username.strip().lstrip("@")
        url = f"{BASE_URL}/people/{clean_user}/shop"

        try:
            resp = self._request(url)
        except Exception as e:
            raise RuntimeError(f"获取 Redbubble 卖家信息失败: {str(e)}")

        soup = BeautifulSoup(resp.text, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        
        artist_info: Dict[str, Any] = {
            "username": clean_user,
            "profile_url": url,
            "title": None,
            "bio": None,
            "total_designs": 0,
            "recent_works": [],
        }

        if script and script.string:
            try:
                data = json.loads(script.string)
                pp = data.get("props", {}).get("pageProps", {})
                
                user_info = pp.get("userInfo") or pp.get("user") or {}
                artist_info["title"] = user_info.get("name") or clean_user
                artist_info["bio"] = user_info.get("bio")
                
                results = pp.get("results", []) or []
                artist_info["total_designs"] = len(results)
                
                for row in results[:20]:
                    inv = row.get("inventoryItem", {}) if isinstance(row, dict) else {}
                    work = inv.get("work", {}) or {}
                    pdp_url = inv.get("productPageUrl") or inv.get("productPageUrls", {}).get("url") or ""
                    previews = inv.get("previewSet", {}).get("previews") or []
                    image_url = previews[0].get("url") if previews else None
                    price_info = inv.get("price", {}) or {}
                    
                    artist_info["recent_works"].append({
                        "work_id": str(work.get("id") or ""),
                        "title": _clean_text(work.get("title")),
                        "price": price_info.get("amount"),
                        "currency": price_info.get("currency", "USD"),
                        "image_url": image_url,
                        "url": pdp_url if pdp_url.startswith("http") else f"{BASE_URL}{pdp_url}",
                    })
            except Exception:
                pass

        if not artist_info["title"]:
            title_tag = soup.find("title")
            artist_info["title"] = _clean_text(title_tag.get_text()) if title_tag else clean_user

        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 创作者代表作图片下载
        if download_images and artist_info.get("recent_works"):
            artist_img_dir = os.path.join(target_dir, "images", f"artist_{clean_user}_{timestamp}")
            for work in artist_info["recent_works"]:
                img_url = work.get("image_url")
                if img_url:
                    fname = f"{work.get('work_id') or 'design'}_{_sanitize_filename(work.get('title') or '')[:30]}.jpg"
                    lp = self._download_image(img_url, artist_img_dir, file_name=fname)
                    work["local_image_path"] = lp

        # 格式化 JSON 存储
        if save_json:
            json_file = os.path.join(target_dir, "json", f"artist_{clean_user}_{timestamp}.json")
            saved_path = self._save_json(artist_info, json_file)
            artist_info["saved_json_path"] = saved_path

        return artist_info

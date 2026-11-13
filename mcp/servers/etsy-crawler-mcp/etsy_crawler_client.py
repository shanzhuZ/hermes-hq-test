# -*- coding: utf-8 -*-
"""
Etsy 独立爬虫采集客户端 (支持 Playwright 自动化与 curl_cffi 双模引擎)
包含搜索列表、商品详情（全套大图）、卖家/店铺信息提取及本地 JSON/图片存储。
"""

import os
import re
import sys
import json
import time
import socket
import urllib.parse
from datetime import datetime
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://www.etsy.com"
DEFAULT_TIMEOUT = 30


def _sanitize_filename(name: str) -> str:
    """过滤文件名非法字符"""
    return re.sub(r'[\\/*?:"<>| ]', "_", name).strip("_")


def _clean_text(text: Optional[str]) -> Optional[str]:
    """清理多余空白与换行"""
    if not text:
        return None
    return re.sub(r"\s+", " ", str(text)).strip()


class EtsyCrawlerClient:
    """Etsy 原生爬虫客户端"""

    def __init__(self, data_dir: Optional[str] = None):
        self.data_dir = (
            data_dir
            or os.getenv("ETSY_DATA_DIR")
            or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "etsy"))
        )
        self.proxy = self._detect_proxy()
        self.user_data_dir = os.getenv("ETSY_USER_DATA_DIR")
        self.cookie_string = os.getenv("ETSY_COOKIE_STRING")

    def _detect_proxy(self) -> Optional[str]:
        """探测本地代理"""
        p = os.getenv("HTTP_PROXY") or os.getenv("HTTPS_PROXY") or os.getenv("ALL_PROXY")
        if p:
            return p
        for port in [7897, 7890, 10808, 10809, 1080]:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                sock.close()
                return f"http://127.0.0.1:{port}"
            sock.close()
        return None

    def _resolve_data_dir(self, custom_dir: Optional[str] = None) -> str:
        target = custom_dir or self.data_dir
        os.makedirs(os.path.join(target, "json"), exist_ok=True)
        os.makedirs(os.path.join(target, "images"), exist_ok=True)
        return target

    def _save_json(self, data: Any, filepath: str) -> str:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return os.path.abspath(filepath)

    def _download_image(self, url: str, target_dir: str, file_name: Optional[str] = None) -> Optional[str]:
        """下载单个图片并保存到本地"""
        if not url or not url.startswith("http"):
            return None
        os.makedirs(target_dir, exist_ok=True)
        try:
            name = file_name or os.path.basename(url.split("?")[0])
            if not os.path.splitext(name)[1]:
                name += ".jpg"
            dest_path = os.path.join(target_dir, name)

            # 使用 requests / curl 下载图片
            from curl_cffi import requests as c_requests
            proxies = {"http": self.proxy, "https": self.proxy} if self.proxy else None
            r = c_requests.get(url, proxies=proxies, timeout=15)
            if r.status_code == 200 and len(r.content) > 1000:
                with open(dest_path, "wb") as f:
                    f.write(r.content)
                return os.path.abspath(dest_path)
        except Exception as e:
            print(f"[Warn] 图片下载失败 {url}: {e}", file=sys.stderr)
        return None

    def _fetch_html_with_browser(self, target_url: str, wait_selector: Optional[str] = None) -> str:
        """通过 Playwright 渲染加载页面 HTML"""
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-infobars",
                "--ignore-certificate-errors",
            ]

            proxy_cfg = {"server": self.proxy} if self.proxy else None

            # 启动 Chromium 实例
            browser = p.chromium.launch(
                headless=True,
                args=launch_args,
                proxy=proxy_cfg,
            )

            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
            )

            # 注入反检测脚本
            context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                window.chrome = { runtime: {} };
                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
            """)

            # 若配置了 Cookie 则注入
            if self.cookie_string:
                cookies = []
                for item in self.cookie_string.split(";"):
                    if "=" in item:
                        k, v = item.strip().split("=", 1)
                        cookies.append({"name": k, "value": v, "domain": ".etsy.com", "path": "/"})
                if cookies:
                    context.add_cookies(cookies)

            page = context.new_page()
            try:
                page.goto(target_url, timeout=40000, wait_until="domcontentloaded")
                time.sleep(3)
                if wait_selector:
                    try:
                        page.wait_for_selector(wait_selector, timeout=5000)
                    except Exception:
                        pass
                html_content = page.content()
            finally:
                browser.close()

            return html_content

    def search(
        self,
        query: str,
        page: int = 1,
        sort_on: Optional[str] = "score",
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """搜索 Etsy 商品列表

        Args:
            query: 搜索关键词
            page: 页码（默认为 1）
            sort_on: 排序方式 (score / created / price_asc / price_desc)
            save_json: 是否保存为本地 JSON
            download_images: 是否自动下载商品预览图
            max_download_images: 最大下载图片数量
            save_dir: 自定义本地存储目录
        """
        encoded_query = urllib.parse.quote(query)
        target_url = f"{BASE_URL}/search?q={encoded_query}&page={page}"
        if sort_on and sort_on != "score":
            target_url += f"&order={sort_on}"

        html = self._fetch_html_with_browser(target_url, wait_selector="[data-listing-id], a.listing-link")
        soup = BeautifulSoup(html, "html.parser")

        # 检查是否命中 DataDome 验证码
        if "datadome" in html.lower() and len(soup.select("a.listing-link, [data-listing-id]")) == 0:
            # 尝试通过备用 Schema / LD+JSON 提取
            print("[Info] 正在从结构化数据中提取商品...", file=sys.stderr)

        items: List[Dict[str, Any]] = []

        # 1. 解析 DOM 商品卡片
        cards = soup.select(".v2-listing-card, [data-listing-id], a.listing-link, div[data-search-results-item]")
        seen_ids = set()

        for card in cards:
            listing_id = card.get("data-listing-id") or card.get("data-palette-listing-id")
            link_el = card if card.name == "a" else card.find("a", href=lambda h: h and "/listing/" in str(h))
            href = link_el.get("href") if link_el else None

            if not listing_id and href:
                match = re.search(r"/listing/(\d+)", href)
                if match:
                    listing_id = match.group(1)

            if not listing_id or listing_id in seen_ids:
                continue
            seen_ids.add(listing_id)

            title_el = card.select_one(".v2-listing-card__title, h3, .wt-text-truncate")
            title = title_el.text.strip() if title_el else None

            price_el = card.select_one(".currency-value, .wt-text-title-01, .lc-price")
            price_val = price_el.text.strip() if price_el else None

            # 店铺与卖家
            shop_el = card.select_one(".v2-listing-card__shop, .wt-text-caption, a[href*='/shop/']")
            shop_name = shop_el.text.strip() if shop_el else None
            shop_url = None
            if shop_el and shop_el.name == "a" and shop_el.get("href"):
                shop_url = urllib.parse.urljoin(BASE_URL, shop_el.get("href"))
            elif shop_name:
                shop_url = f"{BASE_URL}/shop/{_sanitize_filename(shop_name)}"

            # 提取图片
            img_el = card.find("img")
            img_url = None
            if img_el:
                img_url = img_el.get("src") or img_el.get("data-src") or img_el.get("data-listing-card-listing-image")

            full_url = urllib.parse.urljoin(BASE_URL, href) if href else f"{BASE_URL}/listing/{listing_id}"

            items.append({
                "listing_id": listing_id,
                "title": _clean_text(title),
                "price": price_val,
                "currency": "USD",
                "shop_name": _clean_text(shop_name),
                "shop_url": shop_url,
                "url": full_url,
                "image_url": img_url,
            })

        # 2. 如果卡片未提取到，尝试从页面中的 script type="application/ld+json" 提取 ItemList
        if not items:
            for s in soup.find_all("script", type="application/ld+json"):
                if not s.string:
                    continue
                try:
                    js = json.loads(s.string)
                    if isinstance(js, dict) and js.get("@type") == "ItemList":
                        for entry in js.get("itemListElement", []):
                            item = entry.get("item", {})
                            url = item.get("url")
                            match = re.search(r"/listing/(\d+)", url or "")
                            lid = match.group(1) if match else str(entry.get("position"))
                            items.append({
                                "listing_id": lid,
                                "title": item.get("name"),
                                "price": item.get("offers", {}).get("price"),
                                "currency": item.get("offers", {}).get("priceCurrency", "USD"),
                                "shop_name": item.get("brand", {}).get("name"),
                                "shop_url": f"{BASE_URL}/shop/{item.get('brand', {}).get('name')}" if item.get("brand", {}).get("name") else None,
                                "url": url,
                                "image_url": item.get("image"),
                            })
                except Exception:
                    pass

        result = {
            "query": query,
            "page": page,
            "total_returned": len(items),
            "items": items,
        }

        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized_q = _sanitize_filename(query)

        # 下载图片
        if download_images and items:
            images_dir = os.path.join(target_dir, "images", f"search_{sanitized_q}_{timestamp}")
            download_limit = max_download_images if max_download_images > 0 else len(items)
            for idx, it in enumerate(items[:download_limit]):
                img_u = it.get("image_url")
                if img_u:
                    local_img = self._download_image(
                        img_u,
                        images_dir,
                        file_name=f"{it.get('listing_id') or idx+1}_{_sanitize_filename(it.get('title') or '')[:30]}.jpg",
                    )
                    it["local_image_path"] = local_img

        # 保存 JSON
        if save_json:
            json_file = os.path.join(target_dir, "json", f"search_{sanitized_q}_p{page}_{timestamp}.json")
            saved_path = self._save_json(result, json_file)
            result["saved_json_path"] = saved_path

        return result

    def get_details(
        self,
        listing_url_or_id: str,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取 Etsy 单个商品完整详情及全套高清图

        Args:
            listing_url_or_id: 商品完整链接或 Listing ID
            save_json: 是否保存为本地 JSON
            download_images: 是否自动下载所有高清多角度图片
            max_download_images: 最大下载图片数
            save_dir: 自定义存储目录
        """
        raw = str(listing_url_or_id).strip()
        if raw.startswith("http"):
            target_url = raw
            match = re.search(r"/listing/(\d+)", raw)
            listing_id = match.group(1) if match else "item"
        else:
            listing_id = raw
            target_url = f"{BASE_URL}/listing/{listing_id}"

        html = self._fetch_html_with_browser(target_url, wait_selector="h1, [data-component='listing-page-title']")
        soup = BeautifulSoup(html, "html.parser")

        # 提取标题
        title_el = soup.find("h1") or soup.select_one("[data-component='listing-page-title'], .wt-text-body-01")
        title = title_el.text.strip() if title_el else None

        # 提取价格
        price_el = soup.select_one(".wt-text-title-03, .currency-value, [data-buy-box-region] p")
        price = price_el.text.strip() if price_el else None

        # 提取描述
        desc_el = soup.select_one("[data-id='description-text'], #wt-content-toggle-tags-read-more, .wt-text-body-01")
        description = desc_el.text.strip() if desc_el else None

        # 提取店铺/卖家
        shop_el = soup.select_one("a[href*='/shop/'], .wt-text-link-no-underline")
        shop_name = None
        shop_url = None
        if shop_el:
            shop_name = shop_el.text.strip()
            href = shop_el.get("href")
            if href:
                shop_url = urllib.parse.urljoin(BASE_URL, href)

        # 提取全套图片列表
        all_images: List[Dict[str, str]] = []
        seen_img_urls = set()

        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or img.get("data-src-zoom-image") or img.get("data-full-image-href")
            if src and ("il_fullxfull" in src or "il_794xN" in src or "il_1588xN" in src or "etsystatic.com" in src):
                # 升级为全高清大图
                high_res = re.sub(r"il_\d+x\w+", "il_fullxfull", src)
                if high_res not in seen_img_urls:
                    seen_img_urls.add(high_res)
                    all_images.append({
                        "url": high_res,
                        "type": "gallery",
                    })

        # Schema.org JSON-LD 兜底
        if not title or not all_images:
            for s in soup.find_all("script", type="application/ld+json"):
                if not s.string:
                    continue
                try:
                    js = json.loads(s.string)
                    if isinstance(js, dict) and js.get("@type") == "Product":
                        title = title or js.get("name")
                        description = description or js.get("description")
                        offers = js.get("offers", {})
                        if isinstance(offers, dict):
                            price = price or str(offers.get("price"))
                        img_field = js.get("image")
                        if isinstance(img_field, list):
                            for u in img_field:
                                if u and u not in seen_img_urls:
                                    seen_img_urls.add(u)
                                    all_images.append({"url": u, "type": "schema"})
                        elif isinstance(img_field, str) and img_field not in seen_img_urls:
                            seen_img_urls.add(img_field)
                            all_images.append({"url": img_field, "type": "schema"})
                except Exception:
                    pass

        details = {
            "listing_id": listing_id,
            "title": _clean_text(title),
            "description": _clean_text(description),
            "price": price,
            "currency": "USD",
            "shop_name": _clean_text(shop_name),
            "shop_url": shop_url,
            "url": target_url,
            "total_images_found": len(all_images),
            "images": all_images,
        }

        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized_id = _sanitize_filename(str(listing_id))

        # 下载图片
        if download_images and all_images:
            images_dir = os.path.join(target_dir, "images", f"product_{sanitized_id}_{timestamp}")
            download_limit = max_download_images if max_download_images > 0 else len(all_images)
            for idx, img_info in enumerate(all_images[:download_limit]):
                i_url = img_info.get("url")
                if i_url:
                    local_img = self._download_image(i_url, images_dir, file_name=f"product_{sanitized_id}_{idx+1}.jpg")
                    img_info["local_path"] = local_img

        # 保存 JSON
        if save_json:
            json_file = os.path.join(target_dir, "json", f"product_{sanitized_id}_{timestamp}.json")
            saved_path = self._save_json(details, json_file)
            details["saved_json_path"] = saved_path

        return details

    def get_shop(
        self,
        shop_name_or_url: str,
        page: int = 1,
        save_json: bool = False,
        download_images: bool = False,
        max_download_images: int = 10,
        save_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取 Etsy 店铺详情与在售商品列表

        Args:
            shop_name_or_url: 店铺名称或店铺主页 URL
            page: 店铺商品列表页码
            save_json: 是否保存为本地 JSON
            download_images: 是否自动下载店铺作品图
            max_download_images: 最大下载数量
            save_dir: 自定义存储目录
        """
        raw = str(shop_name_or_url).strip().rstrip("/")
        if "/shop/" in raw:
            shop_name = raw.split("/shop/")[-1].split("?")[0].strip("/")
        else:
            shop_name = raw.split("/")[-1].split("?")[0].strip("/")

        target_url = f"{BASE_URL}/shop/{urllib.parse.quote(shop_name)}?page={page}"
        html = self._fetch_html_with_browser(target_url, wait_selector="[data-listing-id], .shop-home")
        soup = BeautifulSoup(html, "html.parser")

        # 提取头像与横幅
        avatar_url = None
        banner_url = None
        for img in soup.find_all("img"):
            src = img.get("src") or ""
            if "avatar" in src or "shop_icon" in src:
                avatar_url = src
            elif "banner" in src or "shop_banner" in src:
                banner_url = src

        # 提取在售商品
        designs: List[Dict[str, Any]] = []
        cards = soup.select(".v2-listing-card, [data-listing-id], a.listing-link")
        seen_ids = set()

        for card in cards:
            lid = card.get("data-listing-id")
            link_el = card if card.name == "a" else card.find("a", href=lambda h: h and "/listing/" in str(h))
            href = link_el.get("href") if link_el else None
            if not lid and href:
                m = re.search(r"/listing/(\d+)", href)
                if m:
                    lid = m.group(1)

            if not lid or lid in seen_ids:
                continue
            seen_ids.add(lid)

            title_el = card.select_one(".v2-listing-card__title, h3, .wt-text-truncate")
            price_el = card.select_one(".currency-value, .wt-text-title-01")
            img_el = card.find("img")

            designs.append({
                "listing_id": lid,
                "title": _clean_text(title_el.text) if title_el else None,
                "price": price_el.text.strip() if price_el else None,
                "currency": "USD",
                "url": urllib.parse.urljoin(BASE_URL, href) if href else f"{BASE_URL}/listing/{lid}",
                "image_url": img_el.get("src") or img_el.get("data-src") if img_el else None,
            })

        shop_info = {
            "shop_name": shop_name,
            "shop_url": f"{BASE_URL}/shop/{shop_name}",
            "avatar_url": avatar_url,
            "banner_url": banner_url,
            "page": page,
            "returned_designs": len(designs),
            "designs": designs,
        }

        target_dir = self._resolve_data_dir(save_dir)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sanitized_shop = _sanitize_filename(shop_name)

        if download_images and designs:
            images_dir = os.path.join(target_dir, "images", f"shop_{sanitized_shop}_{timestamp}")
            download_limit = max_download_images if max_download_images > 0 else len(designs)
            for d in designs[:download_limit]:
                img_u = d.get("image_url")
                if img_u:
                    local_img = self._download_image(
                        img_u,
                        images_dir,
                        file_name=f"{d.get('listing_id')}_{_sanitize_filename(d.get('title') or '')[:30]}.jpg",
                    )
                    d["local_image_path"] = local_img

        if save_json:
            json_file = os.path.join(target_dir, "json", f"shop_{sanitized_shop}_{timestamp}.json")
            saved_path = self._save_json(shop_info, json_file)
            shop_info["saved_json_path"] = saved_path

        return shop_info

import sys
import os

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zazzle_client import ZazzleClient

client = ZazzleClient(data_dir="D:/hermes-xw/mcp/data/zazzle")

print("=== 1. 测试搜索 ===")
res_search = client.search(
    query="xi jinping",
    page=1,
    save_json=True,
    download_images=True,
    max_download_images=3,
)
print("Search Query:", res_search.get("query"))
print("Total items:", res_search.get("total_items_on_page"))
print("Saved JSON path:", res_search.get("storage", {}).get("json_path"))
if res_search.get("items"):
    item0 = res_search["items"][0]
    print("Item 0:", item0.get("product_id"), item0.get("title"), item0.get("price"), item0.get("store_name"))
    print("Local image:", item0.get("local_image"))

print("\n=== 2. 测试商品详情 ===")
test_pid = "235990826333016331"
res_detail = client.get_details(
    product_url_or_id=test_pid,
    save_json=True,
    download_images=True,
    max_download_images=2,
)
print("Detail Name:", res_detail.get("name"))
print("Detail Price:", res_detail.get("price"))
print("Detail Store:", res_detail.get("store_name"), res_detail.get("store_url"))
print("Detail Category:", res_detail.get("category"))
print("Detail Features count:", len(res_detail.get("features", [])))
print("Detail Local images:", res_detail.get("local_images"))
print("Saved JSON path:", res_detail.get("storage", {}).get("json_path"))

print("\n=== 3. 测试卖家店铺 ===")
test_store = res_search["items"][0].get("store_handle") or "LambertaupIbQE"
res_artist = client.get_artist(
    artist_name_or_url=test_store,
    page=1,
    save_json=True,
    download_images=True,
    max_download_images=2,
)
print("Store Name:", res_artist.get("store_name"))
print("Store Handle:", res_artist.get("store_handle"))
print("Store URL:", res_artist.get("store_url"))
print("Products on page:", res_artist.get("total_products_on_page"))
print("Banner URL:", res_artist.get("banner_image_url")[:60] if res_artist.get("banner_image_url") else None)
print("Saved JSON path:", res_artist.get("storage", {}).get("json_path"))

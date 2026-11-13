"""Walmart MCP 客户端三工具实测脚本"""

import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from walmart_client import WalmartClient

client = WalmartClient(data_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))

try:
    # ── 1. 搜索 ──
    print("=" * 70)
    print("【1】搜索 xijinping")
    r = client.search("xijinping", save_json=True, download_images=True, max_download_images=3)
    if r.get("error"):
        print("失败:", r["error"])
        sys.exit(1)
    print(f"共 {r['total_items_on_page']} 条 | 最大页 {r.get('max_page')}")
    for it in r["items"][:5]:
        print(f"  - [{it['item_id']}] {(it['title'] or '')[:52]}")
        print(f"      价格={it['price']} 评分={it['rating']} 卖家={it['seller_name']}")
    filled = sum(1 for x in r["items"] if x["title"] and x["price"] and x["seller_name"])
    print(f"字段完整条目: {filled}/{len(r['items'])}")
    print("JSON:", r["storage"]["json_path"])
    print("已下载图片:", sum(1 for x in r["items"] if x.get("local_image")))

    # ── 2. 详情（挑一个第三方卖家商品，便于验证卖家链路）──
    target = next(
        (x for x in r["items"] if x.get("seller_name") and x["seller_name"] != "Walmart.com"),
        r["items"][0],
    )
    print("\n" + "=" * 70)
    print(f"【2】商品详情 {target['item_id']}")
    d = client.get_details(target["item_id"], save_json=True, download_images=True, max_download_images=3)
    if d.get("error"):
        print("失败:", d["error"])
    else:
        print("名称:", (d["name"] or "")[:70])
        print("品牌:", d["brand"], "| 分类:", d["category"])
        print("价格:", d["price"], "| 评分:", d["rating"], "| 评论数:", d["review_count"])
        print("图片数:", len(d["images"]), "| 已下载:", len(d["local_images"]))
        print("规格条数:", len(d["specifications"]), "| 卖点条数:", len(d["highlights"]))
        print("描述片段:", (d["long_description"] or d["short_description"] or "")[:120])
        print("卖家:", json.dumps(d["seller"], ensure_ascii=False, indent=2))
        print("JSON:", d["storage"]["json_path"])

    # ── 3. 卖家 ──
    cid = (d.get("seller") or {}).get("catalog_seller_id")
    print("\n" + "=" * 70)
    if cid:
        print(f"【3】卖家店铺 {cid}")
        s = client.get_seller(str(cid), save_json=True, download_images=True, max_download_images=3)
        if s.get("error"):
            print("失败:", s["error"])
        else:
            print("展示名:", s["display_name"], "| 注册名:", s["registered_name"])
            print("类型:", s["seller_type"], "| 评分:", s["rating"], "| 评论:", s["review_count"])
            print("联系:", json.dumps(s["contact"], ensure_ascii=False))
            print("地址:", json.dumps(s["address"], ensure_ascii=False))
            print("简介:", (s["about"] or "")[:110])
            print("在售商品:", s["total_products_on_page"])
            for p in s["products"][:3]:
                print(f"  - [{p['item_id']}] {(p['title'] or '')[:50]} {p['price']}")
            print("JSON:", s["storage"]["json_path"])
    else:
        print("【3】跳过：该商品为 Walmart 自营，无第三方卖家店铺")
finally:
    client.close()
    print("\n浏览器已关闭")

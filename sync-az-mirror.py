#!/usr/bin/env python3
"""
sync-az-mirror.py — 把 ARAMZS (aramzs.cn) 数据镜像到插件目录 azdata/，
供 Sona 通过 Pengu 同源通道 (https://plugins/sona_cachebust/azdata/...) 读取。

为什么需要：客户端 CEF 开着 webSecurity，aramzs.cn 不返回任何 CORS 头，
客户端内 fetch 直连必被拦（[AZ] 出装抓取失败）。插件目录是同源静态服务，
不受 CORS 限制。

用法：
  python sync-az-mirror.py            # 同步（generation 相同则跳过英雄下载）
  python sync-az-mirror.py --force    # 强制全量重下
"""
import json
import shutil
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MIRROR = Path(__file__).resolve().parent / "azdata"
UA = {"User-Agent": "Mozilla/5.0 sona-az-mirror/1.0"}
DELAY = 0.25
CST = timezone(timedelta(hours=8))


def get(url, timeout=20, retries=2):
    last = None
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers=UA)
            with urlopen(req, timeout=timeout) as r:
                return r.read()
        except HTTPError as e:
            if e.code == 404:
                raise
            last = e
        except (URLError, OSError) as e:
            last = e
        if attempt < retries:
            time.sleep(1 + attempt)
    raise last


def champion_ids():
    """从 Data Dragon 取全部英雄数字 ID。"""
    try:
        versions = json.loads(get("https://ddragon.leagueoflegends.com/api/versions.json", timeout=15))
        v = versions[0]
        data = json.loads(get(
            "https://ddragon.leagueoflegends.com/cdn/%s/data/zh_CN/champion.json" % v, timeout=15))
        return sorted(int(x["key"]) for x in data["data"].values()), v
    except Exception as e:
        print("[WARN] ddragon 获取失败: %r" % e)
        return [], None


def write_meta():
    """生成 meta.json：英雄职业 tags + 海斗(map12)可购买装备白名单。
    插件用它做两件事：按职业给出门装/鞋子；过滤路线里的无效装备 ID。"""
    print("[meta] 拉取 ddragon 最新版本 ...")
    versions = json.loads(get("https://ddragon.leagueoflegends.com/api/versions.json", timeout=15))
    ver = versions[0]
    champ = json.loads(get(
        "https://ddragon.leagueoflegends.com/cdn/%s/data/zh_CN/champion.json" % ver, timeout=15))
    roles = {str(x["key"]): x.get("tags", []) for x in champ["data"].values()}
    items = json.loads(get(
        "https://ddragon.leagueoflegends.com/cdn/%s/data/zh_CN/item.json" % ver, timeout=20))
    valid = sorted(int(k) for k, it in items["data"].items()
                   if it.get("maps", {}).get("12") and it.get("gold", {}).get("total", 0) > 0)
    meta = {"version": ver, "generatedAt": datetime.now(CST).isoformat(),
            "roles": roles, "validItems": valid}
    (MIRROR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    print("[meta] 完成：ddragon %s | %d 个英雄职业 | %d 个海斗可购买装备"
          % (ver, len(roles), len(valid)))


def main():
    force = "--force" in sys.argv
    MIRROR.mkdir(exist_ok=True)

    write_meta()
    if "--meta-only" in sys.argv:
        print("仅更新 meta.json，结束。")
        return

    print("[1/4] 拉取 ARAMZS manifest ...")
    man_bytes = get("https://www.aramzs.cn/data/manifest.json")
    man = json.loads(man_bytes)
    gen = man.get("generation")
    if not gen:
        raise SystemExit("[FAIL] manifest 无 generation")
    print("  generation =", gen, "| dataDate =", man.get("dataDate"))

    gen_dir = MIRROR / gen

    # generation 未变且已同步过 → 跳过
    mfile = MIRROR / "manifest.json"
    if not force and mfile.exists():
        try:
            old = json.loads(mfile.read_text(encoding="utf-8"))
            if old.get("generation") == gen and old.get("mirrorStats", {}).get("ok", 0) > 0:
                age_h = (datetime.now(CST) - datetime.fromisoformat(old["mirrorSyncedAt"])).total_seconds() / 3600
                print("[SKIP] 镜像已是 %s（%.1f 小时前同步，%d 个英雄）。加 --force 强制重下。"
                      % (gen, age_h, old["mirrorStats"]["ok"]))
                return
        except Exception:
            pass

    print("[2/4] 下载 catalog.json ...")
    gen_dir.mkdir(parents=True, exist_ok=True)
    cat_file = gen_dir / "catalog.json"
    if not force and cat_file.exists():
        print("  已存在，跳过")
    else:
        cat_file.write_bytes(get("https://www.aramzs.cn/data/%s/catalog.json" % gen))
        print("  完成")

    print("[3/4] 获取英雄列表并下载 champion JSON ...")
    ids, ddver = champion_ids()
    if not ids:
        raise SystemExit("[FAIL] 拿不到英雄 ID 列表，无法镜像")
    print("  ddragon %s：%d 个英雄" % (ddver, len(ids)))

    champ_dir = gen_dir / "high" / "champions"
    champ_dir.mkdir(parents=True, exist_ok=True)
    ok = skip404 = failed = 0
    fail_list = []
    for n, cid in enumerate(ids, 1):
        f = champ_dir / ("%d.json" % cid)
        if not force and f.exists() and f.stat().st_size > 0:
            ok += 1
            continue
        try:
            f.write_bytes(get("https://www.aramzs.cn/data/%s/high/champions/%d.json" % (gen, cid)))
            ok += 1
        except HTTPError as e:
            if e.code == 404:
                skip404 += 1  # aramzs 上没有该英雄数据
            else:
                failed += 1
                fail_list.append((cid, "HTTP %d" % e.code))
        except Exception as e:
            failed += 1
            fail_list.append((cid, repr(e)[:60]))
        if n % 20 == 0:
            print("  进度 %d/%d (ok=%d skip404=%d fail=%d)" % (n, len(ids), ok, skip404, failed))
        time.sleep(DELAY)

    print("[4/4] 写入镜像 manifest 并清理旧 generation ...")
    man_out = dict(man)
    man_out["mirrorSyncedAt"] = datetime.now(CST).isoformat()
    man_out["mirrorStats"] = {"ok": ok, "skip404": skip404, "failed": failed}
    mfile.write_text(json.dumps(man_out, ensure_ascii=False, indent=1), encoding="utf-8")

    for d in MIRROR.iterdir():
        if d.is_dir() and d.name != gen:
            shutil.rmtree(d)
            print("  已删除旧 generation:", d.name)

    print("=" * 50)
    print("镜像同步完成：%s" % gen_dir)
    print("  成功 %d | aramzs 无数据 %d | 失败 %d" % (ok, skip404, failed))
    if fail_list:
        print("  失败明细:", fail_list[:20])
    print("镜像目录总大小: %.1f MB" % (sum(f.stat().st_size for f in MIRROR.rglob("*") if f.is_file()) / 1048576))


if __name__ == "__main__":
    main()

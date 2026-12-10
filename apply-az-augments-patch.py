#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 Sona 的「海克斯单件推荐」数据源从 ARAM.GG 换成 ARAMZS 海斗实测数据。

用法：
  python apply-az-augments-patch.py            # 应用
  python apply-az-augments-patch.py --revert   # 回滚到打本补丁前的状态
  python apply-az-augments-patch.py --status   # 查看是否已应用

设计：
  - 新增 AZgetAugments(championId)：
      * 复用 AZgetBuild._c 的 manifest / champion JSON 缓存（不重复抓）
      * 额外抓 /data/{generation}/catalog.json 取稀有度（prismatic/gold/silver → 8/4/1）
      * 从 champion JSON 的 augments.all 取单件 winRate / pickRate（样本 >= 5000 才纳入）
      * 输出与 Q3 完全一致的 [{rarity, items:[{id,pickRate,winRate}]}]，界面零改动
      * 每组按胜率 → 选取率排序，取前 5 件
  - G3 里 augments 字段改为 AZaug || Q3(m.augments, f)
      * 出装抓取失败（az 为空）时不尝试海克斯抓取，直接回退原数据源
      * 海克斯抓取失败也回退原数据源
  - 不触碰 ARAMZS 出装补丁、UI 组件、其他任何逻辑

备份：index.js.bak-before-az-augments-20261209（首次应用前自动生成）
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TARGET = BASE / "index.js"
BACKUP = BASE / "index.js.bak-before-az-augments-20261209"

# 单件海克斯抓取；依赖同作用域已有的 Y1(稀有度映射) / Ld(排序) / ws(数值安全)
HELPER = r'''async function AZgetAugments(t){try{const c=AZgetBuild._c||(AZgetBuild._c={manifest:null,ts:0,champ:new Map()});let mf=c.manifest;if(!mf||Date.now()-c.ts>36e5){const r0=await fetch("https://www.aramzs.cn/data/manifest.json",{signal:AbortSignal.timeout?AbortSignal.timeout(10000):void 0});if(!r0.ok)throw new Error("manifest "+r0.status);mf=await r0.json();c.manifest=mf;c.ts=Date.now()}const gen=mf.generation;if(!gen)throw new Error("no generation");let d=c.champ.get(t);if(!d){const r1=await fetch(`https://www.aramzs.cn/data/${gen}/high/champions/${t}.json`,{signal:AbortSignal.timeout?AbortSignal.timeout(12000):void 0});if(!r1.ok)throw new Error("champions "+r1.status);d=await r1.json();c.champ.set(t,d)}let cat=AZgetAugments._c;if(!cat||cat.gen!==gen){const r2=await fetch(`https://www.aramzs.cn/data/${gen}/catalog.json`,{signal:AbortSignal.timeout?AbortSignal.timeout(15000):void 0});if(!r2.ok)throw new Error("catalog "+r2.status);const j=await r2.json();cat={gen:gen,aug:j.augments||{}};AZgetAugments._c=cat}const map=new Map;for(const x of(d.augments&&d.augments.all||[])){if((x.sampleCount||0)<5e3)continue;const meta=cat.aug[String(x.id)],r=Y1(meta&&meta.rarity);if(!Number.isFinite(x.id)||r==null||!Number.isFinite(x.winRate))continue;const arr=map.get(r)||[];arr.push({id:x.id,pickRate:ws(x.pickRate),winRate:ws(x.winRate)}),map.set(r,arr)}const out=Array.from(map.entries()).sort(([a],[b])=>Ld(a)-Ld(b)).map(([r,items])=>({rarity:r,items:items.sort((a,b)=>b.winRate-a.winRate||b.pickRate-a.pickRate).slice(0,5)}));return out.length?out:null}catch(e){console.warn("[AZ] 海克斯抓取失败，回退原数据源:",e);return null}}
'''

G3_ANCHOR = 'async function G3(t,n,i,l){'
CALL_ANCHOR = 'A=H3(m.items),AZ=az&&az.core&&az.core.length>=3?az:null;return('
CALL_NEW = 'A=H3(m.items),AZ=az&&az.core&&az.core.length>=3?az:null;const AZaug=AZ?await AZgetAugments(t.championId):null;return('
AUG_OLD = 'augments:Q3(m.augments,f),meta:void 0'
AUG_NEW = 'augments:AZaug||Q3(m.augments,f),meta:void 0'


def status():
    s = TARGET.read_text(encoding="utf-8")
    print("APPLIED" if 'async function AZgetAugments(' in s else "NOT_APPLIED")


def apply():
    s = TARGET.read_text(encoding="utf-8")
    if 'async function AZgetAugments(' in s:
        print("ALREADY_PATCHED")
        return
    if not BACKUP.exists():
        BACKUP.write_text(s, encoding="utf-8", newline="")
        print(f"BACKUP_CREATED {BACKUP.name}")

    i = s.find(G3_ANCHOR)
    if i < 0:
        raise SystemExit("G3 anchor not found")
    if 'async function AZgetBuild(' not in s[:i]:
        raise SystemExit("AZ build helper missing before G3")
    s = s[:i] + HELPER + s[i:]

    for old, new, label in [
        (CALL_ANCHOR, CALL_NEW, "call"),
        (AUG_OLD, AUG_NEW, "augments"),
    ]:
        c = s.count(old)
        if c != 1:
            raise SystemExit(f"{label} count={c}, expected 1")
        s = s.replace(old, new)

    TARGET.write_text(s, encoding="utf-8", newline="")
    print(f"PATCHED delta={len(s.encode('utf-8'))}")


def revert():
    if not BACKUP.exists():
        raise SystemExit("no backup found")
    TARGET.write_text(BACKUP.read_text(encoding="utf-8"), encoding="utf-8", newline="")
    print("REVERTED")


if __name__ == "__main__":
    if "--revert" in sys.argv:
        revert()
    elif "--status" in sys.argv:
        status()
    else:
        apply()

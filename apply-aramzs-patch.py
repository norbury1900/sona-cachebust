#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 Sona 出装源从「海斗实验室 HTML」换成「ARAMZS routes JSON」。

用法：
  python apply-aramzs-patch.py            # 应用
  python apply-aramzs-patch.py --revert   # 回滚到打本补丁前的状态

设计：
  1) 新增 AZgetBuild(championId)：
     - GET https://www.aramzs.cn/data/manifest.json 取 generation（带 1h 缓存）
     - GET /data/{gen}/high/champions/{id}.json
     - 遍历 builds.filtered/unfiltered -> profiles -> routes
     - 过滤：样本 >= 5000、3 件、首件 != 3118（残疫不能第一件）
     - 按 route.winRate 降序取最优
     - 前 3 件作 coreItems（保持购买顺序）；用 items.filtered.all 补 3 件作 lastItems
     - 失败回退 null -> G3 用原逻辑
  2) G3 里 HDgetBuild -> AZgetBuild
  3) coreItems 构造时注入 win = play * (100 - idx) 保证 Vr() 排序不破坏顺序

备份：index.js.bak-before-aramzs-20261209（首次应用前自动生成）
"""
import sys
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
TARGET = BASE / "index.js"
BACKUP = BASE / "index.js.bak-before-aramzs-20261209"

HELPER = r'''async function AZgetBuild(t){try{const cache=AZgetBuild._c||(AZgetBuild._c={manifest:null,ts:0,champ:new Map()});let mf=cache.manifest;if(!mf||Date.now()-cache.ts>36e5){const r0=await fetch("https://www.aramzs.cn/data/manifest.json",{signal:AbortSignal.timeout?AbortSignal.timeout(10000):void 0});if(!r0.ok)throw new Error("manifest "+r0.status);mf=await r0.json();cache.manifest=mf;cache.ts=Date.now()}const gen=mf.generation;if(!gen)throw new Error("no generation");let d=cache.champ.get(t);if(!d){const url=`https://www.aramzs.cn/data/${gen}/high/champions/${t}.json`,r1=await fetch(url,{signal:AbortSignal.timeout?AbortSignal.timeout(12000):void 0});if(!r1.ok)throw new Error("champions "+r1.status);d=await r1.json();cache.champ.set(t,d)}const routes=[];for(const scope of ["filtered","unfiltered"])for(const b of(d.builds&&d.builds[scope]||[]))for(const p of(b.profiles||[]))for(const r of(p.routes||[])){if((r.sampleCount||0)<5e3||!Array.isArray(r.itemIds)||r.itemIds.length<3)continue;if(r.itemIds[0]===3118)continue;routes.push(r)}if(!routes.length)return null;routes.sort((a,b)=>(b.sampleCount||0)-(a.sampleCount||0)||(b.winRate||0)-(a.winRate||0));const best=routes[0],core=best.itemIds.slice(0,3).map((id,i)=>({ids:[id],win:(100-i)*1e6,play:1e6,pick_rate:0}));const used=new Set(best.itemIds);const pool=((d.items&&d.items.filtered&&d.items.filtered.all)||[]).filter(x=>x.id&&!used.has(x.id)&&(x.sampleCount||0)>=1e5).sort((a,b)=>(b.winRate||0)-(a.winRate||0)).slice(0,3).map((x,i)=>({ids:[x.id],win:(100-i)*1e6,play:1e6,pick_rate:0}));return{core,last:pool,version:mf.version||"",route:best.itemIds.slice(0,3).join(","),win:best.winRate,samples:best.sampleCount}}catch(e){console.warn("[AZ] 出装抓取失败，回退原数据源:",e);return null}}
'''

OLD_HELPER_START = 'async function HDgetBuild(t)'
OLD_HELPER_END = 'async function G3(t,n,i,l){'

OLD_PROMISE = 'const[r,m,f,hd]=await Promise.all(['
NEW_PROMISE = 'const[r,m,f,az]=await Promise.all(['
OLD_FETCH = 'HDgetBuild(t.championId)]),p=r&&I1(r)?r:null,g=r==null?void 0:r.data,y=P3(m.coreItemBuilds),A=H3(m.items),HY=hd&&hd.length>=3?hd:null;'
NEW_FETCH = 'AZgetBuild(t.championId)]),p=r&&I1(r)?r:null,g=r==null?void 0:r.data,y=P3(m.coreItemBuilds),A=H3(m.items),AZ=az&&az.core&&az.core.length>=3?az:null;'
OLD_CORE = 'coreItems:HY??(y.length>0?y:(g==null?void 0:g.core_items)??[]),prismItems:[],lastItems:HY?[]:(A.length>0?A:(g==null?void 0:g.last_items)??[]),'
NEW_CORE = 'coreItems:AZ?AZ.core:(y.length>0?y:(g==null?void 0:g.core_items)??[]),prismItems:[],lastItems:AZ?(AZ.last||[]):(A.length>0?A:(g==null?void 0:g.last_items)??[]),'


def apply():
    s = TARGET.read_text(encoding="utf-8")
    if not BACKUP.exists():
        BACKUP.write_text(s, encoding="utf-8", newline="")
        print(f"BACKUP_CREATED {BACKUP.name}")

    if 'async function AZgetBuild(' in s:
        print("ALREADY_PATCHED")
        return

    i = s.find(OLD_HELPER_START)
    j = s.find(OLD_HELPER_END, i)
    if i < 0 or j < 0:
        raise SystemExit(f"helper span not found: {i},{j}")
    old_helper = s[i:j]
    if 'HDgetBuild' not in old_helper:
        raise SystemExit("expected HD helper in span")
    s = s[:i] + HELPER + s[j:]

    for old, new, label in [
        (OLD_PROMISE, NEW_PROMISE, "promise"),
        (OLD_FETCH, NEW_FETCH, "fetch"),
        (OLD_CORE, NEW_CORE, "core"),
    ]:
        c = s.count(old)
        if c != 1:
            raise SystemExit(f"{label} count={c}, expected 1")
        s = s.replace(old, new)

    TARGET.write_text(s, encoding="utf-8", newline="")
    print(f"PATCHED delta={len(s)}")


def revert():
    if not BACKUP.exists():
        raise SystemExit("no backup found")
    data = BACKUP.read_text(encoding="utf-8")
    TARGET.write_text(data, encoding="utf-8", newline="")
    print("REVERTED")


if __name__ == "__main__":
    if "--revert" in sys.argv:
        revert()
    else:
        apply()

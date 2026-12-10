#!/usr/bin/env python3
"""
apply-az-normalize-patch.py — 出装规范化补丁（2026-12-09）

修复用户报的出装问题：
  1. 核心装每件一个块、各占一行，缺件时编号断号（亚索"1、3"）→ 合并为
     单块「核心出装」，3 件排一行；核心不足 3 件自动从后续池补位。
  2. 总件数 6（3 核心 + 3 后续）→ 9（前 3 核心固定 + 后 6 可选）。
  3. 海斗路径无出门装/鞋子 → G3 按职业（ddragon tags，来自 azdata/meta.json）
     注入出门装与第 4 件鞋子。守护者系列(2061-2064)已从游戏移除，改用现存替代：
     坦克=巨人腰带 1011 / 战士=燃烧宝石 3067 / 辅助=多兰之盾 1054 /
     物理=暴风之剑 1038 / 法师(含提莫 Marksman+Mage)=遗失的章节 3802。
     鞋子：法师靴 3020 / 狂战士胫甲 3006 / 铁板靴 3047 / 明朗之靴 3158 /
     默认水银之靴 3111；卡西奥佩娅(69)不出鞋。
  4. AZgetBuild 路线/装备池按 meta.json 的海斗可购买白名单过滤无效装备 ID；
     路线最低门槛放宽到 2 件有效（补位机制兜底）；后续池 3→6 件。
  5. 后续装备不再按价格倒序（v3），保持 ARAMZS 胜率序；鞋子固定排第 4 件
     （后续块第一格）。

结构变化（A3 输出块）：
  [出门装 1件] [棱彩装备(仅竞技场)] [核心出装 3件一行] [后续装备 ≤6件(鞋子在首)]

用法：python apply-az-normalize-patch.py          # 应用（幂等）
      python apply-az-normalize-patch.py --revert # 回滚
      python apply-az-normalize-patch.py --status # 查看状态
"""
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent / "index.js"

OLD_AZGET = '''async function AZgetBuild(t){try{const cache=AZgetBuild._c||(AZgetBuild._c={manifest:null,ts:0,champ:new Map()});let mf=cache.manifest;if(!mf||Date.now()-cache.ts>36e5){mf=await AZfetchJSON("/manifest.json",true);cache.stale=mf.mirrorSyncedAt?(Date.now()-new Date(mf.mirrorSyncedAt).getTime())>2592e5:false;cache.manifest=mf;cache.ts=Date.now()}const gen=mf.generation;if(!gen)throw new Error("no generation");let d=cache.champ.get(t);if(!d){d=await AZfetchJSON(`/${gen}/high/champions/${t}.json`);cache.champ.set(t,d)}const routes=[];for(const scope of ["filtered","unfiltered"])for(const b of(d.builds&&d.builds[scope]||[]))for(const p of(b.profiles||[]))for(const r of(p.routes||[])){if((r.sampleCount||0)<5e3||!Array.isArray(r.itemIds)||r.itemIds.length<3)continue;if(r.itemIds[0]===3118)continue;routes.push(r)}if(!routes.length)return null;routes.sort((a,b)=>(b.sampleCount||0)-(a.sampleCount||0)||(b.winRate||0)-(a.winRate||0));const best=routes[0],core=best.itemIds.slice(0,3).map((id,i)=>({ids:[id],win:(100-i)*1e6,play:1e6,pick_rate:0}));const used=new Set(best.itemIds);const pool=((d.items&&d.items.filtered&&d.items.filtered.all)||[]).filter(x=>x.id&&!used.has(x.id)&&(x.sampleCount||0)>=1e5).sort((a,b)=>(b.winRate||0)-(a.winRate||0)).slice(0,3).map((x,i)=>({ids:[x.id],win:(100-i)*1e6,play:1e6,pick_rate:0}));return{core,last:pool,version:mf.version||"",route:best.itemIds.slice(0,3).join(","),win:best.winRate,samples:best.sampleCount,stale:!!cache.stale}}catch(e){console.warn("[AZ] 出装抓取失败，回退原数据源: "+(e&&e.message||String(e)));return null}}'''

NEW_AZGET = '''async function AZgetBuild(t){try{const cache=AZgetBuild._c||(AZgetBuild._c={manifest:null,ts:0,champ:new Map(),meta:null,metaTs:0});let mf=cache.manifest;if(!mf||Date.now()-cache.ts>36e5){mf=await AZfetchJSON("/manifest.json",true);cache.stale=mf.mirrorSyncedAt?(Date.now()-new Date(mf.mirrorSyncedAt).getTime())>2592e5:false;cache.manifest=mf;cache.ts=Date.now()}const gen=mf.generation;if(!gen)throw new Error("no generation");let d=cache.champ.get(t);if(!d){d=await AZfetchJSON(`/${gen}/high/champions/${t}.json`);cache.champ.set(t,d)}const meta=await AZgetMeta(),valid=meta.valid.size>0?meta.valid:null;const routes=[];for(const scope of ["filtered","unfiltered"])for(const b of(d.builds&&d.builds[scope]||[]))for(const p of(b.profiles||[]))for(const r of(p.routes||[])){if((r.sampleCount||0)<5e3||!Array.isArray(r.itemIds))continue;const rids=r.itemIds.filter(x=>!valid||valid.has(x));if(rids.length<2)continue;if(rids[0]===3118)continue;routes.push({itemIds:rids,sampleCount:r.sampleCount,winRate:r.winRate})}if(!routes.length)return null;routes.sort((a,b)=>(b.sampleCount||0)-(a.sampleCount||0)||(b.winRate||0)-(a.winRate||0));const best=routes[0],core=best.itemIds.slice(0,3).map((id,i)=>({ids:[id],win:(100-i)*1e6,play:1e6,pick_rate:0}));const used=new Set(best.itemIds);const poolArr=((d.items&&d.items.filtered&&d.items.filtered.all)||[]).filter(x=>x.id&&!used.has(x.id)&&!AZ_BOOT_IDS.has(x.id)&&(!valid||valid.has(x.id))&&(x.sampleCount||0)>=2e4).sort((a,b)=>(b.winRate||0)-(a.winRate||0));while(core.length<3&&poolArr.length>0){const x=poolArr.shift();core.push({ids:[x.id],win:(100-core.length)*1e6,play:1e6,pick_rate:0})}const pool=poolArr.slice(0,9).map((x,i)=>({ids:[x.id],win:(100-i)*1e6,play:1e6,pick_rate:0}));return{core,last:pool,version:mf.version||"",route:best.itemIds.slice(0,3).join(","),win:best.winRate,samples:best.sampleCount,stale:!!cache.stale}}catch(e){console.warn("[AZ] 出装抓取失败，回退原数据源: "+(e&&e.message||String(e)));return null}}'''

HELPERS = '''const AZ_BOOT_IDS=new Set([1001,3006,3009,3010,3020,3047,3111,3158,771001,773006,773009,773020,773047,773111,773117,773158]);
async function AZgetMeta(){const c=AZgetBuild._c||(AZgetBuild._c={manifest:null,ts:0,champ:new Map(),meta:null,metaTs:0});if(c.meta&&Date.now()-c.metaTs<36e5)return c.meta;try{const m=await AZfetchJSON("/meta.json",true);c.meta={roles:m.roles||{},valid:new Set(m.validItems||[])}}catch(e){c.meta={roles:{},valid:new Set()}}c.metaTs=Date.now();return c.meta}
function AZstarterFor(tags){const T=Array.isArray(tags)?tags:[],has=x=>T.indexOf(x)>=0;if(has("Tank"))return 1011;if(has("Fighter"))return 3067;if(has("Support"))return 1054;if(has("Marksman")&&has("Mage"))return 3802;if(has("Marksman")||has("Assassin"))return 1038;if(has("Mage"))return 3802;return 1036}
function AZbootsFor(tags,cid){if(cid===69)return 0;const T=Array.isArray(tags)?tags:[],has=x=>T.indexOf(x)>=0;if(has("Mage")&&!has("Tank")&&!has("Support"))return 3020;if(has("Marksman"))return 3006;if(has("Tank"))return 3047;if(has("Support"))return 3158;if(has("Assassin"))return 3111;return 3111}
'''

OLD_G3_MID = ',AZ=az&&az.core&&az.core.length>=3?az:null;const AZaug=AZ?await AZgetAugments(t.championId):null;'
NEW_G3_MID = ''',AZ=az&&az.core&&az.core.length>=3?az:null;let AZst=null,AZbt=null;if(AZ){try{const zmeta=await AZgetMeta(),ztags=zmeta.roles[String(t.championId)]||[];const zsid=AZstarterFor(ztags),zbid=AZbootsFor(ztags,t.championId);if(zsid)AZst=[{ids:[zsid],win:1e6,play:1e6,pick_rate:0}];if(zbid)AZbt=[{ids:[zbid],win:1e6,play:1e6,pick_rate:0}]}catch(e){}}const AZaug=AZ?await AZgetAugments(t.championId):null;'''

OLD_FIELDS = 'starterItems:(g==null?void 0:g.starter_items)??[],boots:(g==null?void 0:g.boots)??[],'
NEW_FIELDS = 'starterItems:AZst||((g==null?void 0:g.starter_items)??[]),boots:AZbt||((g==null?void 0:g.boots)??[]),'

OLD_A3 = '''function A3(t){const n=[],i=Vr(t.starterItems),l=Vr(t.boots),r=Vr(t.prismItems),m=Vr(t.coreItems),f=Vr(t.lastItems);return i.slice(0,3).forEach((p,g)=>{Fr(n,`${g+1}. 出门装`,p.ids)}),Fr(n,`${n.length+1}. 鞋子`,ch(l)),r.length>0&&Fr(n,`${n.length+1}. 棱彩装备`,ch(r)),m.slice(0,9).forEach((p,g)=>{Fr(n,`${n.length+1}. 核心装 ${g+1}`,p.ids)}),Fr(n,`${n.length+1}. 后续装备`,v3(ch(f))),n}'''

NEW_A3 = '''function A3(t){const n=[],i=Vr(t.starterItems||[]),l=Vr(t.boots||[]),r=Vr(t.prismItems||[]),m=t.coreItems||[],f=t.lastItems||[];if(i.length>0)Fr(n,`${n.length+1}. 出门装`,ch([i[0]]));if(r.length>0)Fr(n,`${n.length+1}. 棱彩装备`,ch(r));const coreIds=ch(m).slice(0,3),coreSet=new Set(coreIds);const lastIds=ch(f).filter(x=>!coreSet.has(x));for(const x of lastIds){if(coreIds.length>=3)break;coreIds.push(x),coreSet.add(x)}const laterIds=[];if(l.length>0){const b0=ch(l)[0];b0&&!coreSet.has(b0)&&(laterIds.push(b0),coreSet.add(b0))}for(const x of lastIds){if(laterIds.length>=6)break;coreSet.has(x)||laterIds.push(x)}if(coreIds.length>0)Fr(n,`${n.length+1}. 核心出装`,coreIds);if(laterIds.length>0)Fr(n,`${n.length+1}. 后续装备`,laterIds);return n}'''

PAIRS = [
    ("helpers", HELPERS + "async function AZgetBuild(t){try{", None),  # 特殊处理
    ("AZgetBody", OLD_AZGET, NEW_AZGET),
    ("G3-starter", OLD_G3_MID, NEW_G3_MID),
    ("G3-fields", OLD_FIELDS, NEW_FIELDS),
    ("A3-blocks", OLD_A3, NEW_A3),
]


def apply(s):
    # helpers 特殊：锚点 = AZgetBuild 函数头；幂等键 = AZgetMeta 是否已存在
    if "function AZgetMeta(" not in s:
        head = "async function AZgetBuild(t){try{"
        if s.count(head) != 1:
            raise SystemExit("[FAIL] helpers 锚点异常 count=%d" % s.count(head))
        s = s.replace(head, HELPERS + head)
        print("  [ok]   helpers")
    else:
        print("  [skip] helpers 已应用")
    for name, old, new in PAIRS[1:]:
        o = s.count(old)
        if o == 0:
            print("  [skip] %s（锚点不存在，视为已应用或已被后续补丁改写）" % name)
            continue
        if o != 1:
            raise SystemExit("[FAIL] %s 锚点数量=%d，期望 1" % (name, o))
        s = s.replace(old, new)
        print("  [ok]   %s" % name)
    return s


def revert(s):
    # helpers
    if HELPERS in s:
        s = s.replace(HELPERS, "")
        print("  [ok]   helpers 已移除")
    else:
        print("  [skip] helpers 不存在")
    for name, old, new in PAIRS[1:]:
        c = s.count(new)
        if c == 1:
            s = s.replace(new, old)
            print("  [ok]   %s 已回滚" % name)
        elif c == 0:
            print("  [skip] %s 未应用" % name)
        else:
            raise SystemExit("[FAIL] %s 反向锚点=%d" % (name, c))
    return s


def status(s):
    marks = [
        ("helpers", "function AZgetMeta("),
        ("AZgetBody", "const meta=await AZgetMeta(),valid=meta.valid.size>0?meta.valid:null;"),
        ("G3-starter", "let AZst=null,AZbt=null;"),
        ("G3-fields", "starterItems:AZst||"),
        ("A3-blocks", "核心出装"),
    ]
    print("== 补丁状态 ==")
    for name, key in marks:
        print("  %-11s %s" % (name, "已应用" if key in s else "未应用"))


def main():
    argv = sys.argv[1:]
    s = TARGET.read_text(encoding="utf-8")
    if "--status" in argv:
        status(s)
    elif "--revert" in argv:
        TARGET.write_text(revert(s), encoding="utf-8", newline="")
        print("REVERTED")
    else:
        TARGET.write_text(apply(s), encoding="utf-8", newline="")
        print("PATCHED")


if __name__ == "__main__":
    main()

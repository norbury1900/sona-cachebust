#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sona 稳健性补丁（2026-12-09）

背景：嚎哭深渊自定义模式下配装面板全空，底部报
      OP.GG 请求失败：Cannot read properties of null (reading 'win_rate')

本补丁修四处，全部为「防崩 + 让海克斯区块能渲染」，不改数据口径：

  1) Z3() 的 N1 分支：average_stats 为 null 时读 .rank/.tier/.pick_rate 会崩
     → 加 ??{} 与逐项 null 保护
  2) X3()：average_stats 为 null 时 "tier_data" in null 直接抛 TypeError；
     meta 为 null 时读 meta.match_count 也会崩
     → 加 ??{} 与 (t.meta||{}) 保护
  3) 面板海克斯区块渲染条件 B：原为 b1(t)||mode==="arena"，
     自定义嚎哭深渊走 ARAMZS 时 mode==="aram"，条件不成立 → 海克斯区块不显示
     → 加上 mode==="aram"
  4) U3() 的 OP.GG 分支整体 try/catch：OP.GG 数据结构再坏也只降级为
     「无 OP.GG 数据」，不再让整个面板空掉；ARAMZS 分支不受影响

用法：
  python apply-aram-robust-patch.py            # 应用
  python apply-aram-robust-patch.py --status   # 查看状态
  python apply-aram-robust-patch.py --revert   # 回滚
"""

import sys
from pathlib import Path

TARGET = Path(__file__).with_name("index.js")

# ---- 1) Z3 的 N1 分支 ----
OLD_Z3 = (
    'function Z3(t){if(N1(t)){const i=t.data.summary.average_stats;'
    'return[`排名 #${i.rank||"-"}`,`Tier ${i.tier||"-"}`,'
    '`登场 ${(i.pick_rate*100).toFixed(1)}%`]}'
)
NEW_Z3 = (
    'function Z3(t){if(N1(t)){const i=(t.data.summary.average_stats)||{};'
    'return[`排名 #${i.rank||"-"}`,`Tier ${i.tier||"-"}`,'
    '`登场 ${i.pick_rate!=null?(i.pick_rate*100).toFixed(1)+"%":"-"}`]}'
)

# ---- 2) X3 ----
OLD_X3 = (
    'function X3(t){const n=t.data.summary.average_stats,'
    'i="tier_data"in n?n.tier_data:void 0,'
)
NEW_X3 = (
    'function X3(t){const n=(t.data.summary.average_stats)||{},'
    'i="tier_data"in n?n.tier_data:void 0,'
)

OLD_META = (
    'matchCount:t.meta.match_count??null,version:t.meta.version,'
    'updatedAt:t.meta.analyzed_at??t.meta.cached_at??""'
)
NEW_META = (
    'matchCount:(t.meta||{}).match_count??null,version:(t.meta||{}).version,'
    'updatedAt:(t.meta||{}).analyzed_at??(t.meta||{}).cached_at??""'
)

# ---- 3) 面板海克斯区块渲染条件 ----
OLD_B = 'B=b1(t)||(n==null?void 0:n.mode)==="arena",'
NEW_B = 'B=b1(t)||(n==null?void 0:n.mode)==="arena"||(n==null?void 0:n.mode)==="aram",'

# ---- 4) U3 的 OP.GG 分支包 try/catch ----
OLD_U3 = (
    'async function U3(t){if(t.championId<=0)return null;'
    'const n=fn(t),i=n==="ranked"?t.position==="none"?Yg:t.position:"none",l=R1(t);'
    'if(await AZisARAM(t))return G3(t,"aram",i,l);'
    'const r=await J1({id:t.championId,mode:n,tier:l,position:i}),'
    'm=m3(r),f=I1(r)?r:null,p=N1(r)?r:null,g=r.data;'
    'return{mode:n,modeLabel:Ud(n,t),version:r.meta.version,position:i,summary:Z3(r),'
    'summonerSpells:(f==null?void 0:f.data.summoner_spells)??[],'
    'starterItems:g.starter_items??[],boots:g.boots??[],coreItems:g.core_items??[],'
    'prismItems:(p==null?void 0:p.data.prism_items)??[],lastItems:g.last_items??[],'
    'runePages:(f==null?void 0:f.data.runes)??[],matchups:f?F3(f.data.counters):[],'
    'augments:K3(m),meta:X3(r)}}'
)

NEW_U3 = (
    'async function U3(t){if(t.championId<=0)return null;'
    'const n=fn(t),i=n==="ranked"?t.position==="none"?Yg:t.position:"none",l=R1(t);'
    'if(await AZisARAM(t))return G3(t,"aram",i,l);'
    'try{const r=await J1({id:t.championId,mode:n,tier:l,position:i}),'
    'm=m3(r),f=I1(r)?r:null,p=N1(r)?r:null,g=r.data;'
    'return{mode:n,modeLabel:Ud(n,t),version:(r.meta||{}).version,position:i,summary:Z3(r),'
    'summonerSpells:(f==null?void 0:f.data.summoner_spells)??[],'
    'starterItems:g.starter_items??[],boots:g.boots??[],coreItems:g.core_items??[],'
    'prismItems:(p==null?void 0:p.data.prism_items)??[],lastItems:g.last_items??[],'
    'runePages:(f==null?void 0:f.data.runes)??[],matchups:f?F3(f.data.counters):[],'
    'augments:K3(m),meta:X3(r)}}'
    'catch(e){'
    'b.warn("[OPGG] 配装推荐解析失败，降级为空结果（面板不再整块报错）:",e);'
    'return{mode:n,modeLabel:Ud(n,t),version:"",position:i,summary:[],'
    'summonerSpells:[],starterItems:[],boots:[],coreItems:[],prismItems:[],'
    'lastItems:[],runePages:[],matchups:[],augments:[],meta:void 0,'
    'warning:"OP.GG 数据暂时不可用（接口结构变化或网络受限）。"}}'
    '}'
)

PAIRS = [
    ("Z3-N1", OLD_Z3, NEW_Z3),
    ("X3-avg", OLD_X3, NEW_X3),
    ("X3-meta", OLD_META, NEW_META),
    ("panel-B", OLD_B, NEW_B),
]

# U3-try 单独处理：后续 apply-aram-fallback-patch.py 会在 U3 前面插入
# ARAM 分支的 try/catch，导致本脚本的整段锚点失配。因此状态检测改用
# 「特征字符串」判断，避免误报；回滚时也按特征定位。
U3_APPLIED_MARK = "OP.GG 数据暂时不可用"
U3_OLD_MARK = "augments:K3(m),meta:X3(r)}}"


def status(s: str):
    print("== 补丁状态 ==")
    for name, old, new in PAIRS:
        o = s.count(old)
        n = s.count(new)
        if n == 1 and o == 0:
            st = "已应用"
        elif o == 1 and n == 0:
            st = "未应用"
        else:
            st = f"异常 (old={o}, new={n})"
        print(f"  {name:10s} {st}")
    if U3_APPLIED_MARK in s:
        print("  U3-try     已应用")
    elif U3_OLD_MARK in s:
        print("  U3-try     未应用")
    else:
        print("  U3-try     异常（未找到特征串，U3 可能已被其他补丁改动）")


def apply(s: str) -> str:
    for name, old, new in PAIRS:
        c = s.count(old)
        if c == 0 and s.count(new) == 1:
            print(f"  [skip] {name} 已应用")
            continue
        if c != 1:
            raise SystemExit(f"[FAIL] {name} 锚点数量={c}，期望 1（文件可能被改动）")
        s = s.replace(old, new)
        print(f"  [ok]   {name}")
    # U3-try：仅当特征串都不存在时才尝试整段替换
    if U3_APPLIED_MARK in s:
        print("  [skip] U3-try 已应用")
    elif s.count(OLD_U3) == 1:
        s = s.replace(OLD_U3, NEW_U3)
        print("  [ok]   U3-try")
    else:
        raise SystemExit(
            "[FAIL] U3-try：既无已应用特征，也找不到原始锚点。"
            "请先 --revert apply-aram-fallback-patch.py 再重试。"
        )
    return s


def revert(s: str) -> str:
    for name, old, new in PAIRS:
        c = s.count(new)
        if c == 0 and s.count(old) == 1:
            print(f"  [skip] {name} 未应用")
            continue
        if c != 1:
            raise SystemExit(f"[FAIL] {name} 反向锚点数量={c}，期望 1")
        s = s.replace(new, old)
        print(f"  [ok]   {name} 已回滚")
    if U3_APPLIED_MARK in s and s.count(NEW_U3) == 1:
        s = s.replace(NEW_U3, OLD_U3)
        print("  [ok]   U3-try 已回滚")
    elif U3_APPLIED_MARK in s:
        print("  [skip] U3-try 已应用但整段锚点失配（ARAM fallback 已在其前插入代码），"
              "需先 --revert apply-aram-fallback-patch.py")
    else:
        print("  [skip] U3-try 未应用")
    return s


def main():
    s = TARGET.read_text(encoding="utf-8")
    if "--status" in sys.argv:
        status(s)
        return
    if "--revert" in sys.argv:
        print("== 回滚 ==")
        TARGET.write_text(revert(s), encoding="utf-8", newline="")
        print("REVERTED")
        return
    print("== 应用 ==")
    TARGET.write_text(apply(s), encoding="utf-8", newline="")
    print("PATCHED")


if __name__ == "__main__":
    main()

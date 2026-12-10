#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sona ARAM 分支兜底补丁（2026-12-09 19:30）

背景：19:13 的 apply-aram-robust-patch.py 只给 U3 的 OP.GG 分支加了 try/catch，
      但 ARAM 分支 `if(await AZisARAM(t))return G3(t,"aram",i,l);` 仍是裸调用。
      G3 内部并发 4 个请求（OP.GG / ARAM.GG 推荐 / ARAM.GG 海克斯 / ARAMZS），
      任一抛错都会让整个 U3 reject → 面板显示「OP.GG 请求失败：<原始异常>」。
      这解释了为什么 19:02 那次启动（aram-mode 补丁已在磁盘）仍报
      Cannot read properties of null (reading 'win_rate')。

本补丁两处：

  1) U3 的 ARAM 分支包 try/catch：G3 失败时降级为空结果 + warning，
     面板不再整块报错；核心装备/海克斯区块正常渲染为空。
  2) AZisARAM 增加 lobby 兜底：自定义局在选人阶段 gameflowSession 可能
     拿不到 map / queue，额外读 /lol-lobby/v2/lobby 的 gameConfig.mapId，
     mapId===12 同样判为大乱斗。

用法：
  python apply-aram-fallback-patch.py            # 应用
  python apply-aram-fallback-patch.py --status   # 查看状态
  python apply-aram-fallback-patch.py --revert   # 回滚
"""

import sys
from pathlib import Path

TARGET = Path(__file__).with_name("index.js")

# ---- 1) U3 的 ARAM 分支包 try/catch ----
OLD_U3 = 'if(await AZisARAM(t))return G3(t,"aram",i,l);try{'
NEW_U3 = (
    'if(await AZisARAM(t)){'
    'try{return await G3(t,"aram",i,l)}'
    'catch(e){'
    'b.warn("[ARAM] 大乱斗配装推荐获取失败，降级为空结果:",e);'
    'return{mode:"aram",modeLabel:Ud("aram",t),version:"",position:i,summary:[],'
    'summonerSpells:[],starterItems:[],boots:[],coreItems:[],prismItems:[],'
    'lastItems:[],runePages:[],matchups:[],augments:[],meta:void 0,'
    'warning:"大乱斗配装数据暂时不可用（数据源请求失败或网络受限）。"}}'
    '}'
    'try{'
)

# ---- 2) AZisARAM 增加 lobby 兜底 ----
OLD_AZ_SESSION = (
    'const s=await x.getGameflowSession().catch(()=>null);'
    'const q=(s==null?void 0:s.gameData)==null?void 0:s.gameData.queue;'
)
NEW_AZ_SESSION = (
    'const s=await x.getGameflowSession().catch(()=>null);'
    'const lb=await x.getLobby().catch(()=>null);'
    'const q=(s==null?void 0:s.gameData)==null?void 0:s.gameData.queue;'
)

OLD_AZ_MID = (
    'const mid=(s==null?void 0:s.map)==null?void 0:s.map.id;'
)
# 注意：必须给整个三元表达式加括号，否则 `??` 会落在三元的第三分支内，
# 条件为真（s.map 缺失）时直接返回 undefined，lobby 兜底永远不执行。
NEW_AZ_MID = (
    'const mid=((s==null?void 0:s.map)==null?void 0:s.map.id)'
    '??((lb==null?void 0:lb.gameConfig)==null?void 0:lb.gameConfig.mapId);'
)

PAIRS = [
    ("U3-aram-try", OLD_U3, NEW_U3),
    ("AZ-lobby-fetch", OLD_AZ_SESSION, NEW_AZ_SESSION),
    ("AZ-lobby-mapId", OLD_AZ_MID, NEW_AZ_MID),
]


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
        print(f"  {name:16s} {st}")


def apply(s: str) -> str:
    for name, old, new in PAIRS:
        c = s.count(old)
        if c == 0 and s.count(new) == 1:
            print(f"  [skip] {name} 已应用")
            continue
        if c != 1:
            raise SystemExit(f"[FAIL] {name} 锚点数量={c}，期望 1")
        s = s.replace(old, new)
        print(f"  [ok]   {name}")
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

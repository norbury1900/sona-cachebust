#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
让「嚎哭深渊自定义 / 经典大乱斗」也走 ARAMZS 出装，而不是走已坏的 OP.GG。

背景：
  U3() 里只有 gameMode==="kiwi"（海克斯大乱斗）才走 G3 → ARAMZS。
  自定义嚎哭深渊 / 经典大乱斗的 gameMode 是 CLASSIC 或 ARAM，
  fn() 归成 ranked → 走 J1() OP.GG → Z3() 读 null.win_rate 抛错 → 整面板空。

改法：
  新增 async function AZisARAM(t)：
    1) gameMode 已是 kiwi / aram → 直接 true
    2) 否则拉 gameflowSession，map.id===12（嚎哭深渊）或 queue.gameMode 为
       ARAM/KIWI → true；1 分钟缓存；失败回退 lh(t) 原判断
  U3 的分支改成 await AZisARAM(t)。
  另外给 Z3() 的 average_stats 加 null 保护：OP.GG 数据结构变化时不再抛
  Cannot read properties of null (reading 'win_rate') 导致整面板空。

用法：
  python apply-aram-mode-patch.py            # 应用
  python apply-aram-mode-patch.py --revert   # 回滚
  python apply-aram-mode-patch.py --status   # 查状态

备份：index.js.bak-before-aram-mode-20261209
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TARGET = BASE / "index.js"
BACKUP = BASE / "index.js.bak-before-aram-mode-20261209"

HELPER = r'''async function AZisARAM(t){try{const gm=String(t.gameMode||"").toLowerCase();if(gm==="kiwi"||gm==="aram")return true;const c=AZisARAM._c;if(c&&Date.now()-c.ts<6e4&&c.gm===gm&&c.q===t.queueId)return c.v;const s=await x.getGameflowSession().catch(()=>null);const q=(s==null?void 0:s.gameData)==null?void 0:s.gameData.queue;const qg=String((q==null?void 0:q.gameMode)||"").toUpperCase();const mid=(s==null?void 0:s.map)==null?void 0:s.map.id;const v=mid===12||qg==="ARAM"||qg==="KIWI";AZisARAM._c={ts:Date.now(),gm:gm,q:t.queueId,v:v};return v}catch(e){return lh(t)}}
'''

# 插在 U3 定义之前（AZgetBuild helper 之后）
INSERT_ANCHOR = 'async function U3(t){'
OLD_BRANCH = 'if(lh(t))return G3(t,n,i,l);'
NEW_BRANCH = 'if(await AZisARAM(t))return G3(t,"aram",i,l);'

# Z3 null 保护：average_stats 为 null 时不再抛错
Z3_OLD = 'const n=t.data.summary.average_stats;return[`总体胜率 ${(n.win_rate*100).toFixed(1)}%`,`登场 ${(n.pick_rate*100).toFixed(1)}%`,`Tier ${n.tier||"-"}`]'
Z3_NEW = 'const n=t.data.summary.average_stats??{};return[`总体胜率 ${n.win_rate!=null?(n.win_rate*100).toFixed(1)+"%":"-"}`,`登场 ${n.pick_rate!=null?(n.pick_rate*100).toFixed(1)+"%":"-"}`,`Tier ${n.tier||"-"}`]'


def status():
    s = TARGET.read_text(encoding="utf-8")
    print("APPLIED" if 'async function AZisARAM(' in s else "NOT_APPLIED")


def apply():
    s = TARGET.read_text(encoding="utf-8")
    if 'async function AZisARAM(' in s:
        print("ALREADY_PATCHED")
        return
    if not BACKUP.exists():
        BACKUP.write_text(s, encoding="utf-8", newline="")
        print(f"BACKUP_CREATED {BACKUP.name}")

    i = s.find(INSERT_ANCHOR)
    if i < 0:
        raise SystemExit("U3 anchor not found")
    s = s[:i] + HELPER + s[i:]

    for old, new, label in [
        (OLD_BRANCH, NEW_BRANCH, "branch"),
        (Z3_OLD, Z3_NEW, "z3-null"),
    ]:
        c = s.count(old)
        if c != 1:
            raise SystemExit(f"{label} count={c}, expected 1")
        s = s.replace(old, new)

    TARGET.write_text(s, encoding="utf-8", newline="")
    print("PATCHED")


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

#!/usr/bin/env python3
"""
apply-az-mirror-patch.py — ARAMZS 数据改走「本地镜像优先 + 直连兜底」。

背景：客户端 CEF 108 webSecurity 开启，aramzs.cn 不返回 CORS 头，
插件内 fetch 直连必被拦截（[AZ] 出装抓取失败 ×3，见 2026-12-09 日志）。
Pengu 的插件目录是同源静态服务，不受 CORS 限制。

配套：sync-az-mirror.py 把 aramzs 数据同步到插件目录 azdata/。

改动（全部可逆）：
  1. 新增 AZbases() / AZfetchJSON(path,bust)：先试镜像（//plugins/<目录>/azdata），
     失败再试直连 www.aramzs.cn；镜像 manifest 带 mirrorSyncedAt，超 3 天记 stale。
  2. AZgetBuild / AZgetAugments 的 manifest / champion / catalog 共 5 处 fetch
     全部改走 AZfetchJSON。
  3. AZgetBuild 返回增加 stale 标记；G3 在镜像过期时给面板 warning 提示。
  4. 两处 catch 的 console.warn 由对象改为字符串拼接（CEF 日志会截断对象，
     字符串才能把真实错误写进 LeagueClientUx.log）。
"""
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent / "index.js"

HELPER = (
    'function AZbases(){try{if(typeof Zo==="string"&&Zo.indexOf("plugins")>=0)'
    'return[Zo+"azdata","https://www.aramzs.cn/data"]}catch(e){}'
    'return["https://www.aramzs.cn/data"]}'
    'async function AZfetchJSON(path,bust){let err=null;'
    'for(const base of AZbases()){const tag=base.indexOf("plugins")>=0?"镜像":"直连";'
    'try{const u=base+path+(bust?"?t="+Date.now():"");'
    'const r=await fetch(u,{signal:AbortSignal.timeout?AbortSignal.timeout(12000):void 0});'
    'if(!r.ok)throw new Error("HTTP "+r.status);return await r.json()}'
    'catch(e){err=e;try{b.warn("[AZ] "+tag+"读取失败 "+path+": "+(e&&e.message||String(e)))}catch(_){}}}'
    'throw err||new Error("AZ 所有来源均失败")}\n'
)

PAIRS = [
    # 1. helper 注入（锚点：U3 兜底结尾 + AZgetBuild 函数头，保证幂等）
    ("helper",
     '（接口结构变化或网络受限）。"}}}async function AZgetBuild(t){try{',
     '（接口结构变化或网络受限）。"}}}' + HELPER + "async function AZgetBuild(t){try{"),

    # 2. AZgetBuild manifest
    ("build-manifest",
     'const r0=await fetch("https://www.aramzs.cn/data/manifest.json",'
     '{signal:AbortSignal.timeout?AbortSignal.timeout(10000):void 0});'
     'if(!r0.ok)throw new Error("manifest "+r0.status);mf=await r0.json();'
     'cache.manifest=mf;cache.ts=Date.now()}',
     'mf=await AZfetchJSON("/manifest.json",true);'
     'cache.stale=mf.mirrorSyncedAt?(Date.now()-new Date(mf.mirrorSyncedAt).getTime())>2592e5:false;'
     'cache.manifest=mf;cache.ts=Date.now()}'),

    # 3. AZgetBuild champion
    ("build-champ",
     'const url=`https://www.aramzs.cn/data/${gen}/high/champions/${t}.json`,'
     'r1=await fetch(url,{signal:AbortSignal.timeout?AbortSignal.timeout(12000):void 0});'
     'if(!r1.ok)throw new Error("champions "+r1.status);d=await r1.json();cache.champ.set(t,d)}',
     'd=await AZfetchJSON(`/${gen}/high/champions/${t}.json`);cache.champ.set(t,d)}'),

    # 4. AZgetBuild return + catch 日志字符串化
    ("build-ret",
     'return{core,last:pool,version:mf.version||"",route:best.itemIds.slice(0,3).join(","),'
     'win:best.winRate,samples:best.sampleCount}}'
     'catch(e){console.warn("[AZ] 出装抓取失败，回退原数据源:",e);return null}}',
     'return{core,last:pool,version:mf.version||"",route:best.itemIds.slice(0,3).join(","),'
     'win:best.winRate,samples:best.sampleCount,stale:!!cache.stale}}'
     'catch(e){console.warn("[AZ] 出装抓取失败，回退原数据源: "+(e&&e.message||String(e)));return null}}'),

    # 5. AZgetAugments manifest
    ("aug-manifest",
     'const r0=await fetch("https://www.aramzs.cn/data/manifest.json",'
     '{signal:AbortSignal.timeout?AbortSignal.timeout(10000):void 0});'
     'if(!r0.ok)throw new Error("manifest "+r0.status);mf=await r0.json();'
     'c.manifest=mf;c.ts=Date.now()}',
     'mf=await AZfetchJSON("/manifest.json",true);'
     'c.stale=mf.mirrorSyncedAt?(Date.now()-new Date(mf.mirrorSyncedAt).getTime())>2592e5:false;'
     'c.manifest=mf;c.ts=Date.now()}'),

    # 6. AZgetAugments champion
    ("aug-champ",
     'const r1=await fetch(`https://www.aramzs.cn/data/${gen}/high/champions/${t}.json`,'
     '{signal:AbortSignal.timeout?AbortSignal.timeout(12000):void 0});'
     'if(!r1.ok)throw new Error("champions "+r1.status);d=await r1.json();c.champ.set(t,d)}',
     'd=await AZfetchJSON(`/${gen}/high/champions/${t}.json`);c.champ.set(t,d)}'),

    # 7. AZgetAugments catalog
    ("aug-catalog",
     'const r2=await fetch(`https://www.aramzs.cn/data/${gen}/catalog.json`,'
     '{signal:AbortSignal.timeout?AbortSignal.timeout(15000):void 0});'
     'if(!r2.ok)throw new Error("catalog "+r2.status);const j=await r2.json();cat={gen:gen,aug:j.augments||{}}',
     'const j=await AZfetchJSON(`/${gen}/catalog.json`);cat={gen:gen,aug:j.augments||{}}'),

    # 8. AZgetAugments catch 日志字符串化
    ("aug-catch",
     'catch(e){console.warn("[AZ] 海克斯抓取失败，回退原数据源:",e);return null}}',
     'catch(e){console.warn("[AZ] 海克斯抓取失败，回退原数据源: "+(e&&e.message||String(e)));return null}}'),

    # 9. G3 镜像过期提示
    ("g3-warning",
     'runePages:[],matchups:[],augments:AZaug||Q3(m.augments,f),meta:void 0}}',
     'runePages:[],matchups:[],augments:AZaug||Q3(m.augments,f),meta:void 0,'
     'warning:AZ&&AZ.stale?"ARAMZS 镜像数据已超 3 天未同步，请在插件目录运行 sync-az-mirror.py 更新":void 0}}'),
]


def apply(s):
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


def revert(s):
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


def status(s):
    for name, old, new in PAIRS:
        o, n = s.count(old), s.count(new)
        if n == 1 and o == 0:
            st = "已应用"
        elif o == 1 and n == 0:
            st = "未应用"
        else:
            st = f"异常 (old={o}, new={n})"
        print(f"  {name:14s} {st}")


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

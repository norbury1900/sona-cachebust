#!/usr/bin/env python3
"""
Sona 出装数据源补丁：ARAM.GG -> 海斗实验室 (haidoulab.cn)

原因：ARAM.GG 的 champion-details JSON 已移除 coreItemBuilds 字段，
Sona 回退到"单件装备按选取率排序"当配装顺序，导致残疫(3118)因
"没法力没问题"海克斯被带火、选取率虚高而排进方案首件。且电刀存在
新旧 ID(3087/223087) 口径分裂，ARAM.GG 只统计新 ID，Sona 认旧 ID，
电刀被算成"没人出"。

改法：G3 装配时并行抓海斗实验室 /hero/{championId}，解析其"推荐装备"
表（按版本强度档位、ID 口径正确），替换 coreItems；清空 lastItems，
避免 ARAM.GG 单件统计里的残疫混入。海斗抓取失败时自动回退原逻辑。

用法：
    python apply-haidou-patch.py          # 应用补丁
    python apply-haidou-patch.py --revert # 回滚（从 .bak-20261209 恢复）

注意：Sona 升级会覆盖 index.js，升级后需重跑本脚本。
"""
import sys, shutil, pathlib

HERE = pathlib.Path(__file__).resolve().parent
TARGET = HERE / "index.js"
BACKUP = HERE / "index.js.bak-20261209"

HELPER = r'''async function HDgetBuild(t){try{const url=`https://www.haidoulab.cn/hero/${t}`,resp=await fetch(url,{signal:AbortSignal.timeout?AbortSignal.timeout(10000):void 0}),html=await resp.text();const i=html.indexOf("推荐装备"),j=html.indexOf("鞋子",i);if(i<0||j<i)return null;const part=html.slice(i,j),ids=[...new Set([...part.matchAll(/href="\/item\/(\d+)"/g)].map(m=>Number(m[1])))].filter(Boolean);if(ids.length<3)return null;return ids.map(id=>({ids:[id],win:0,play:0,pick_rate:0}))}catch(e){console.warn("[HD] 出装抓取失败，回退原数据源:",e);return null}}
'''
ANCHOR = 'async function G3(t,n,i,l){'

OLD_PROMISE = '''const[r,m,f]=await Promise.all([J1({id:t.championId,mode:n,tier:l,position:i}).catch(E=>(b.warn("[OPGG] KIWI 基础配装请求失败，将只使用 ARAM.GG 数据:",E),null)),Br.getChampionRecommendation(t.championId),Br.getMayhemAugmentsZhCn().catch(E=>(b.warn("[ARAMGG] 海克斯稀有度请求失败，将尝试使用客户端资源兜底:",E),{}))]),p=r&&I1(r)?r:null,g=r==null?void 0:r.data,y=P3(m.coreItemBuilds),A=H3(m.items);'''
NEW_PROMISE = '''const[r,m,f,hd]=await Promise.all([J1({id:t.championId,mode:n,tier:l,position:i}).catch(E=>(b.warn("[OPGG] KIWI 基础配装请求失败，将只使用 ARAM.GG 数据:",E),null)),Br.getChampionRecommendation(t.championId),Br.getMayhemAugmentsZhCn().catch(E=>(b.warn("[ARAMGG] 海克斯稀有度请求失败，将尝试使用客户端资源兜底:",E),{})),HDgetBuild(t.championId)]),p=r&&I1(r)?r:null,g=r==null?void 0:r.data,y=P3(m.coreItemBuilds),A=H3(m.items),HY=hd&&hd.length>=3?hd:null;'''

OLD_CORE = '''coreItems:y.length>0?y:(g==null?void 0:g.core_items)??[],prismItems:[],lastItems:A.length>0?A:(g==null?void 0:g.last_items)??[],'''
NEW_CORE = '''coreItems:HY??(y.length>0?y:(g==null?void 0:g.core_items)??[]),prismItems:[],lastItems:HY?[]:(A.length>0?A:(g==null?void 0:g.last_items)??[]),'''

OLD_SLICE = 'm.slice(0,5).forEach((p,g)=>{Fr(n,`${n.length+1}. 核心装 ${g+1}`,p.ids)})'
NEW_SLICE = 'm.slice(0,9).forEach((p,g)=>{Fr(n,`${n.length+1}. 核心装 ${g+1}`,p.ids)})'


def apply():
    s = TARGET.read_text(encoding='utf-8', errors='replace')
    if 'HDgetBuild' in s:
        print('[跳过] 补丁已应用')
        return
    for label, old in [('ANCHOR', ANCHOR), ('PROMISE', OLD_PROMISE),
                       ('CORE', OLD_CORE), ('SLICE', OLD_SLICE)]:
        c = s.count(old)
        if c != 1:
            raise SystemExit(f'[中止] {label} 出现 {c} 次（应为 1），版本可能已变，勿强打补丁')
    if not BACKUP.exists():
        shutil.copy2(TARGET, BACKUP)
        print(f'[备份] {BACKUP.name}')
    s = s.replace(OLD_PROMISE, NEW_PROMISE)
    s = s.replace(OLD_CORE, NEW_CORE)
    s = s.replace(OLD_SLICE, NEW_SLICE)
    s = s.replace(ANCHOR, HELPER + ANCHOR, 1)
    TARGET.write_text(s, encoding='utf-8', newline='')
    print('[完成] 出装数据源已切换为海斗实验室；重启 Pengu Loader 生效')


def revert():
    if not BACKUP.exists():
        raise SystemExit('[中止] 找不到备份文件')
    shutil.copy2(BACKUP, TARGET)
    print('[完成] 已回滚到原始 index.js')


if __name__ == '__main__':
    revert() if '--revert' in sys.argv else apply()

"""Export the semantic OS question bank. Never read source PDF text or answer records."""
import argparse, json, re
from pathlib import Path
from bisect import bisect_right
from hashlib import sha256
from collections import defaultdict, OrderedDict, Counter

ROOT = Path(__file__).resolve().parents[1]
TEX = ROOT / 'latex'
PART = {'p1':'课后习题','p2':'拓展习题','p3':'考研真题','p4':'考试模拟卷'}
TYPES = {'choice':'选择题','fill':'填空题','short':'简答题','application':'综合应用题','calculation':'计算题','programming':'程序设计题'}
# Ordinal 001 is solely a stable identity for unnumbered programming sections (one prompt per paper).
OLD_SAMPLE = ['ose.p2.c01.choice.001','ose.p2.c01.choice.002','ose.p2.c01.fill.028',
 'ose.p2.c02.short.034','ose.p2.c02.short.035','ose.p2.c02.short.036',
 'ose.p2.c02.application.040','ose.p2.c07.choice.009']
REVIEW = ['ose.p1.c01.application.028','ose.p1.c02.short.001','ose.p1.c03.calculation.019',
 'ose.p1.c12.short.021','ose.p1.c12.short.025','ose.p2.c02.short.035','ose.p2.c02.application.040',
 'ose.p2.c07.choice.009','ose.p2.c12.fill.018','ose.p2.c12.fill.019','ose.p3.e1.application.011',
 'ose.p3.e2.application.012','ose.p4.m1.programming.001','ose.p4.m2.programming.001']
MARK = re.compile(r'\\begin\{question\}\{([a-z0-9.]+)\}\{([a-z]+)\}|\\begin\{questionfigure\}\{([a-z0-9.]+)\}|\\end\{(question|questionfigure)\}')
NO_ANSWER = re.compile(r'\\(?:begin\{(?:answer|answerkey)\}|OSEAnswer(?:Cell)?\b|OSERA\b|OSERAnalysis\b|osans\b|osexpl\b)')
KEY = re.compile(r'ose\.(p[1-4])\.(c[0-9]{2}|e[12]|m[12])\.([a-z]+)\.([0-9]{3})')
# Explicit safety omissions are visible; never reconstruct the omitted material.
SAFE = {'ose.p1.c12.short.018':'何谓逻辑炸弹？【编排说明：原题后半问涉及恶意触发条件，本版省略。】',
 'ose.p1.c12.short.021':'什么叫缓冲区溢出？【编排说明：原题后半问涉及攻击实现，本版省略。】',
 'ose.p1.c12.short.024':'什么是文件型病毒？【编排说明：原题后半问涉及感染实现，本版省略。】',
 'ose.p1.c12.short.025':'【编排说明：原题涉及恶意程序规避检测的方法，本版省略。】'}
def require(condition, message):
    if not condition: raise ValueError(message)
def normalize(body,key):
    body=re.sub(r'\\OSEPage\{\d+\}(?:\\OSERDense|\\input\{pages/cn6-layout\}\\osesixstart)?','',body)
    body=re.sub(r'\\(?:OSERDense|osesixstart)\b|\\input\{pages/cn6-exam\}','',body).strip()
    if key in SAFE: return SAFE[key]
    # Printed p.9 crosses the start of its solution inside a shared minipage.
    # Drop just the now-orphaned layout opener; NEVER copy the solution or its diagram.
    if key=='ose.p1.c02.short.001':
        opener=r'\begin{minipage}[c]{.705\linewidth}'
        require(body.count(opener)==1 and r'\end{minipage}' not in body,'Source layout changed for '+key)
        body=body.replace(opener,'',1)
    require(not NO_ANSWER.search(body),'Answer command inside '+key)
    pairs=[]
    for token, env in re.findall(r'\\(begin|end)\{([A-Za-z*]+)\}',body):
        if token=='begin': pairs.append(env)
        else: require(bool(pairs) and pairs.pop()==env,'Broken embedded environment: '+key)
    require(not pairs,'Unclosed embedded environment: '+key)
    for path in re.findall(r'\\input\{([^{}]+)\}',body):
        require(re.fullmatch(r'pages/figures/[a-zA-Z0-9_-]+(?:\.tex)?',path),'Not an approved figure path: '+path)
        p=TEX/path;require((p if p.suffix else p.with_suffix('.tex')).is_file(),'Missing figure: '+path)
    return body
def collect():
    nums=[]; offsets=[]; parts=[]; length=0
    for f in sorted((TEX/'pages').glob('p[0-9][0-9][0-9].tex')):
        nums.append(int(f.stem[1:]));offsets.append(length)
        chunk=re.sub(r'(?<!\\)%[^\n]*','',f.read_text(encoding='utf-8-sig'))+'\n'
        parts.append(chunk);length+=len(chunk)
    require(nums==list(range(1,229)),'Incomplete printed-page set (expected 1–228).')
    source=''.join(parts); current=None; bank={};assets=defaultdict(list)
    for m in MARK.finditer(source):
        if not m[4]:
            require(current is None,'Nested question markers')
            current=(m,'question' if m[1] else 'questionfigure',m[1] or m[3],m[2])
        else:
            require(current is not None and current[1]==m[4],'Orphan or wrong closing marker')
            start,role,key,kind=current;current=None
            body=normalize(source[start.end():m.start()],key)
            if role=='questionfigure': assets[key].append(body); continue
            require(key not in bank and KEY.fullmatch(key) and kind in TYPES,'Bad or repeated key: '+key)
            p1,p2=(nums[bisect_right(offsets,i)-1] for i in (start.start(),m.start()))
            bank[key]={'key':key,'kind':kind,'body':body,'first':p1,'last':p2}
    require(current is None and not (set(assets)-set(bank)),'Unpaired question or external asset')
    require(Counter(k.split('.')[1] for k in bank)==dict(p1=273,p2=429,p3=24,p4=61),'Unexpected book counts; review intake before exporting.')
    return bank,assets
def title(part,unit,cn):
    if part in ('p1','p2'): return PART[part]+' · 第'+str(int(unit[1:]))+'章　'+cn[int(unit[1:])]
    return ('考研真题卷' if part=='p3' else '考试模拟卷')+'（'+('一' if unit[1]=='1' else '二')+'）'
def entry_tex(body,display_title):
    return r'''\documentclass[UTF8,twoside,openany,fontset=windows,zihao=-4]{ctexbook}
\usepackage[paperwidth=185mm,paperheight=260mm,inner=17mm,outer=19mm,top=19mm,bottom=20mm,includeheadfoot,headheight=15pt,headsep=4mm,footskip=7mm]{geometry}
\usepackage{moocex-style}
\usepackage{exercise-workbook}
\usepackage{workbook/ose-workbook}
\renewcommand{\WBTitle}{计算机操作系统习题与考研真题解析（慕课版）}
\renewcommand{\WBHeaderTitle}{操作系统习题与考研真题解析 · 做题本}
\renewcommand{\contentsname}{做题本目录}
\hypersetup{pdftitle={计算机操作系统习题与考研真题解析（慕课版） · ''' + display_title + r'''}}
\begin{document}
\hypersetup{pageanchor=false}
\input{info/info}
\pagenumbering{arabic}
\hypersetup{pageanchor=true}
\pagestyle{wbworkbook}\OSEMainSize
\WBTableOfContents
'''+'\n'.join(body)+'\n'+r'\end{document}'+'\n'
def generate(keys,profile,bank,assets):
    if not keys: raise ValueError('Empty selection')
    require(len(keys)==len(set(keys)),'Duplicate requested key')
    missing=set(keys)-set(bank);require(not missing,'Unknown keys: '+', '.join(sorted(missing)))
    # Preserve the original book's order even when the caller gives a shuffled list.
    keep=set(keys);items=[dict(v) for k,v in bank.items() if k in keep];known={}
    for x in items:
        key=x['key'];x['attachments']=assets.get(key,[])
        x['body']+='\n'+'\n'.join(r'\begin{center}'+v+r'\end{center}' for v in x['attachments'])
        for role,n in re.findall(r'\\OSE(Figure|Table)\{([0-9-]+)\}',x['body']):
            label=('图' if role=='Figure' else '表')+n
            require(label not in known,'Duplicate workbook figure/table: '+label)
            known[label]=('f' if role=='Figure' else 't')+'.'+n
    cn={int(r[3]):r[4] for r in json.loads((ROOT/'docs/front-contents.json').read_text(encoding='utf-8-sig')) if r[2]=='c' and 85<=r[5]<210}
    def ref(m):
        label=m[2];return (r'\hyperlink{ose.wb.'+known[label]+'}{'+label+'}') if label in known else label
    groups=OrderedDict()
    for x in items:
        part,unit,kind,num=KEY.fullmatch(x['key']).groups()
        require(kind==x['kind'],'Type/key mismatch '+x['key'])
        x['body']=re.sub(r'\\OSEToPage\{(\d+)\}\{([^{}]+)\}',ref,x['body'])
        x['label']=str(int(num))+'.' if kind!='programming' else ''
        groups.setdefault((part,unit),OrderedDict()).setdefault(kind,[]).append(x)
    body=[];manifest=[]
    for (part,unit),by_type in groups.items():
        prefix='ose.'+part+'.'+unit
        body.append(r'\WBChapter{'+prefix+'}{'+title(part,unit,cn)+'}')
        for kind,rows in by_type.items():
            body.append(r'\WBSection{'+prefix+'.'+kind+'}{'+TYPES[kind]+'}')
            for x in rows:
                # For the two original unnumbered programming prompts, the visible marker is a
                # non-numeric label which remains meaningful in the PDF outline.
                label=x['label'] or '程序设计题'
                wrap=(r'\rightskip=0pt plus 1fil\relax ' if x['key'] in {'ose.p1.c08.application.020','ose.p2.c12.choice.010','ose.p2.c12.choice.013'} else '')
                body.append(r'\begin{wbproblem}{'+x['key']+'}{'+kind+'}{'+label+'}%\n'+wrap+x['body']+'\n'+r'\end{wbproblem}')
                manifest.append({k:x[k] for k in ('key','first','last','kind')}|{'label':x['label'],'linked_extra_figures':len(x['attachments']),'explicit_safety_omission':x['key'] in SAFE or '本版省略' in x['body'],'semantic_tex_sha256':sha256(x['body'].encode()).hexdigest()})
    out=TEX/'workbook';out.mkdir(exist_ok=True)
    (out/(profile+'.tex')).write_text(entry_tex(body,'做题本' if profile=='all' else '做题本选编'),encoding='utf-8')
    (out/(profile+'-index.json')).write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'{profile}: {len(manifest)} items, {sum(x["first"]!=x["last"] for x in manifest)} multi-page, {sum(x["linked_extra_figures"] for x in manifest)} detached figures, {sum(x["explicit_safety_omission"] for x in manifest)} visible safety notes')
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_mutually_exclusive_group()
    s.add_argument('--all',action='store_true');s.add_argument('--keys',nargs='+',metavar='KEY');s.add_argument('--review',action='store_true');s.add_argument('--list',action='store_true')
    a=p.parse_args();bank,assets=collect()
    if a.list:
        for k,q in bank.items(): print(k,q['first'],q['last'],sep='\t')
        return
    keys,mode=(list(bank),'all') if a.all else ((a.keys,'selected') if a.keys else ((REVIEW,'review') if a.review else (OLD_SAMPLE,'sample')))
    generate(keys,mode,bank,assets)
if __name__=='__main__': main()

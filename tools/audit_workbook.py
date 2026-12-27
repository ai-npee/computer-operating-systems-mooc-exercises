#!/usr/bin/env python3
"""Independent audit of question-only output from editable exercise-book TeX.

Never reads a source scan. Inputs: reviewed ordinary-book TeX, generated TeX,
optional generated PDF only. Reports keys, locations and hashes, not answers.
"""
from __future__ import annotations
import argparse, bisect, collections, hashlib, json, re, sys
from pathlib import Path
from dataclasses import dataclass

ROLE = r"question|answer|answerkey|questionfigure"
K = r"[a-zA-Z][a-zA-Z0-9]*(?:\.[a-zA-Z0-9]+)*"
VERB = re.compile(r"\\(?:begin)\{(DSCode|Verbatim|verbatim\*?|lstlisting)\}")
MARK = re.compile(r"\\(?:(begin)\{("+ROLE+r")\}\s*\{("+K+r")\}(?:\s*\{([a-z][a-z0-9-]*)\})?|(end)\{("+ROLE+r")\}|(OSEAnswerCell)\{("+K+r")\})")
BAD = re.compile(r"\\(?:begin\{(?:answer|answerkey)\}|OSEAnswer(?:Cell)?(?![a-zA-Z])|OSERA(?![a-zA-Z])|OSERAnalysis(?![a-zA-Z])|osans(?![a-zA-Z])|osexpl(?![a-zA-Z])|DSAnchor\s*\{a\.|hypertarget\s*\{(?:wb\.)?a\.|hyperlink\s*\{(?:wb\.)?a\.)")
TEX_INPUT = re.compile(r"\\(?:input|include)\s*\{([^{}]+)\}")
TEX_TOK = re.compile(r"\\[A-Za-z@]+|\\[^\n]|[^\s]")
# Explicit, reviewed safe replacements. These are not ordinary equivalences:
# only these four stable keys may differ, and exact safe text is required.
SAFE_OMISSION = {
    "ose.p1.c12.short.018":"何谓逻辑炸弹？【编排说明：原题后半问涉及恶意触发条件，本版省略。】",
    "ose.p1.c12.short.021":"什么叫缓冲区溢出？【编排说明：原题后半问涉及攻击实现，本版省略。】",
    "ose.p1.c12.short.024":"什么是文件型病毒？【编排说明：原题后半问涉及感染实现，本版省略。】",
    "ose.p1.c12.short.025":"【编排说明：原题涉及恶意程序规避检测的方法，本版省略。】",
}
# Existing ordinary-book omission markers: exact unchanged body, not a new replacement.
EXISTING_SAFETY_OMISSIONS = {"ose.p2.c12.fill.018","ose.p2.c12.fill.019"}
ANSWER_TEXT = re.compile(r"【(?:答案|解析|算法思想|参考实现)】|\\(?:OSEAnswer|OSERA|OSERAnalysis|osans|osexpl)\b")

def read(p): return Path(p).read_text(encoding="utf-8-sig")
def hashtext(s): return hashlib.sha256(s.encode("utf-8")).hexdigest()
def hashfile(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def countdups(seq): return sorted(k for k,n in collections.Counter(seq).items() if n>1)

def chunks(s):
    """Return (normal or verbatim, source text) segments. TeX comments outside
    verbatim cannot create semantic marks. Keep exact code lines untouched."""
    i=0
    while i<len(s):
        m=VERB.search(s,i)
        if not m:
            yield False,s[i:]; break
        # Ignore a verbatim marker inside a TeX comment.
        j=m.start()
        line0=s.rfind("\n",i,j)+1
        if re.search(r"(?<!\\)%",s[line0:j]):
            end=s.find("\n",j)
            if end<0: yield False,s[i:]; break
            yield False,s[i:end+1];i=end+1;continue
        yield False,s[i:j]
        end=re.search(r"\\end\{"+re.escape(m[1])+r"\}",s[m.end():])
        if not end: raise ValueError("unclosed code environment: "+m[1])
        k=m.end()+end.end()
        yield True,s[j:k]
        i=k

def uncomment(s):
    out=[]
    for iscode,part in chunks(s):
        if iscode: out.append(part);continue
        for line in part.splitlines(keepends=True):
            for m in re.finditer("%",line):
                n=m.start(); prev=line[:n]
                if (len(prev)-len(prev.rstrip("\\")))%2==0:
                    # preserve offsets for parsing; TeX comment treated as whitespace
                    line=prev+" "*(len(line.rstrip("\r\n"))-n)+line[len(line.rstrip("\r\n")):]
                    break
            out.append(line)
    return "".join(out)

def maskcode(s):
    return "".join("".join("\n" if c=="\n" else " " for c in p) if v else p for v,p in chunks(s))

@dataclass
class Rec:
    role:str
    key:str
    kind:str|None
    first:int
    last:int
    body:str
    cells:list
    start:int
    end:int

def source_records(latex):
    files=sorted((latex/"pages").glob("p[0-9][0-9][0-9].tex"))
    nums=[int(p.stem[1:]) for p in files]
    if not nums or nums!=list(range(1,max(nums)+1)):
        raise ValueError("source folios missing or non-contiguous")
    raw=[];offsets=[];n=0
    for f in files:
        offsets.append(n);part=read(f)+"\n";raw.append(part);n+=len(part)
    raw="".join(raw);clean=uncomment(raw);masked=maskcode(clean)
    if not len(raw)==len(clean)==len(masked):raise ValueError("offset mismatch")
    records=[];active=None;figure=None;errs=[]
    def folio(pos):return nums[bisect.bisect_right(offsets,pos)-1]
    for m in MARK.finditer(masked):
        if m[1]:
            role,key,kind=m.group(2,3,4)
            if role in ("answerkey","questionfigure") and kind:
                raise ValueError("unexpected kind: "+key)
            if role in ("question","answer") and not kind:
                raise ValueError("missing kind: "+key)
            if role=="questionfigure":
                if figure or (active and active[1]!="question"):raise ValueError("figure overlap: "+key)
                figure=m
            else:
                if active or figure:raise ValueError("nested role: "+key)
                active=m;cells=[]
        elif m[5]:
            role=m[6]
            start=figure if role=="questionfigure" else active
            if not start or start[2]!=role:raise ValueError("unmatched "+role+" on folio "+str(folio(m.start())))
            # use raw source to retain explicit DS shared-display delimiters
            r=Rec(start[2],start[3],start[4],folio(start.start()),folio(m.start()),raw[start.end():m.start()],list(cells) if role=="answerkey" else [],start.start(),m.end())
            records.append(r)
            if role=="questionfigure":figure=None
            else:active=None
        else:
            if not active or active[2]!="answerkey":raise ValueError("out of answer table: "+m[8])
            cells.append(m[8])
    if active or figure:raise ValueError("unclosed role at end of corpus")
    records.sort(key=lambda r:r.start)
    return records,raw,offsets,nums

def inspect_source(records,bank):
    qs={};ans={};tables={};figs=collections.defaultdict(list);cells={};err=[]
    for r in records:
        if r.role=="questionfigure":figs[r.key].append(r);continue
        d={"question":qs,"answer":ans,"answerkey":tables}[r.role]
        if r.key in d:err.append("duplicate source "+r.role+" "+r.key)
        d[r.key]=r
        if r.role=="answerkey":
            for key in r.cells:
                if key in cells:err.append("duplicate grouped answer "+key)
                cells[key]=r.key
    for k in sorted((set(ans)|set(cells)|set(figs))-set(qs)):
        err.append("orphan answer/figure "+k)
    for k in set(ans)&set(qs):
        if ans[k].kind!=qs[k].kind:err.append("mismatched answer kind "+k)
    for k in sorted(set(ans)&set(cells)):err.append("multiple answer owners "+k)
    absent=set(qs)-set(ans)-set(cells)
    shared=set()
    if bank=="ds":
        shared={k for k in absent if qs[k].kind=="experiment" and re.fullmatch(r"lab\.1\.(?:[1-9]|1[0-9]|20)",k) and "lab.1" in tables}
    for k in sorted(absent-shared):err.append("missing explicit answer "+k)
    summary=dict(questions=len(qs),question_kinds=dict(collections.Counter(x.kind for x in qs.values())),
        explicit_answers=len(ans),answer_tables=len(tables),answer_table_cells=len(cells),shared_hint_tasks=len(shared),
        detached_figures=sum(map(len,figs.values())),cross_folio_questions=sum(r.first!=r.last for r in qs.values()),
        cross_folio_answers=sum(r.first!=r.last for r in ans.values()),source_failures=err)
    return qs,ans,tables,figs,shared,summary

def group(s,i):
    while i<len(s) and s[i].isspace():i+=1
    if i==len(s) or s[i]!="{":raise ValueError("expected braced argument at offset "+str(i))
    start=i+1;depth=1;i+=1
    while i<len(s):
        c=s[i]
        if c=="\\":i+=2;continue
        if c=="{":depth+=1
        elif c=="}":
            depth-=1
            if depth==0:return s[start:i],i+1
        i+=1
    raise ValueError("unbalanced argument")

def replace_macro(s,name,n,keep):
    pat=re.compile(r"\\"+re.escape(name)+r"(?![A-Za-z@])\s*")
    out=[];last=0
    for m in pat.finditer(s):
        if m.start()<last:continue
        try:
            a=[];i=m.end()
            for _ in range(n):
                x,i=group(s,i);a.append(x)
        except ValueError:
            continue
        out.append(s[last:m.start()]);out.append(a[keep] if keep is not None else "");last=i
    out.append(s[last:]);return "".join(out)

def remove_ds_shared_row(s):
    return re.sub(r"(?ms)^% DS-shared-display-begin[^\n]*\n.*?^% DS-shared-display-end[^\n]*(?:\n|$)","",s)

def normalize(s,bank):
    """Conservative content equivalence, ignoring whitespace/known presentation
    commands. Verbatim code preserved byte-for-byte except final newline."""
    if bank=="ds":s=remove_ds_shared_row(s)
    s=uncomment(s)
    parts=[]
    for code,p in chunks(s):
        if code:parts.append("CODE:"+p.strip("\r\n"));continue
        # Page setup only, not an arbitrary class of macros.
        p=re.sub(r"\\OSEPage\{\d+\}(?:\\OSERDense|\\input\{pages/cn6-layout\}\\osesixstart)?","",p)
        p=re.sub(r"\\OSERDense\b|\\osesixstart\b","",p)
        p=re.sub(r"\\input\{pages/cn6-exam\}","",p)
        # Original print-width minipage wrappers are presentation only.
        p=re.sub(r"\\begin\{minipage\}(?:\[[tcb]\])?\{(?:\d*\.?\d+\\linewidth)\}|\\end\{minipage\}","",p)
        p=re.sub(r"\\rightskip=0pt\s+plus\s+1fil\\relax\s*","",p)
        p=replace_macro(p,"DSPage",2,None)
        p=re.sub(r"\\input\{([^{}]+)\.tex\}",r"\\input{\1}",p)
        # Cross-reference display text is content. Target page is presentation.
        for name,n,k in (("OSEToPage",2,1),("OSEPairNumber",4,2),("DSRef",2,1),("hyperlink",2,1),("DSAnchor",1,None),("DSBook",4,3),("hypertarget",2,1),("label",1,None)):
            p=replace_macro(p,name,n,k)
        # Neutral center/group wrapper in detached figure export may differ.
        p=re.sub(r"\\(?:begin|end)\{center\}","",p)
        parts.append("TOK:"+chr(31).join(TEX_TOK.findall(p)))
    return "\n".join(parts)

def normalized(s,bank):
    return normalize(s,bank).strip()

def expand_snippets(tex,compiled_root):
    """Only generated snippet inputs may be expanded as workbook problem text.
    Reject duplicate snippet inputs and escapes; never expand original pages."""
    pat=re.compile(r"\\input\{(workbook-snippets/[a-zA-Z0-9._-]+(?:\.tex)?)\}")
    seen=set()
    def repl(m):
        rel=normpath(m[1]);root=compiled_root.resolve()
        path=(root/(rel+".tex")).resolve()
        if not path.is_relative_to(root/"workbook-snippets") or rel in seen:
            raise ValueError("unsafe/duplicate generated snippet "+rel)
        seen.add(rel);body=read(path)
        if pat.search(maskcode(uncomment(body))):raise ValueError("nested workbook snippet: "+rel)
        return body
    return pat.sub(repl,tex)

def ds_context(latex,keys):
    if not any(re.fullmatch(r"lab\.1\.(?:[1-9]|1[0-9]|20)",k) for k in keys):return None
    raw=read(latex/"pages/p246.tex")
    start=re.search(r"\\DSLabel\{【实验内容】\}\s*\n",raw)
    end=re.search(r"\\begin\{question\}\{lab\.1\.1\}",raw)
    if not start or not end or start.end()>=end.start():raise ValueError("reviewed lab1 context boundary missing")
    return raw[start.end():end.start()].strip()

def outside_review(outside,contexts):
    """Fail closed on free content outside the question export. The known
    workbook preamble/heading commands are presentation. Any future front matter
    is an explicit review gate, not implicitly whitelisted as question text."""
    text=outside
    for c in contexts:
        if text.count(c)!=1:raise ValueError("required shared context missing or repeated")
        text=text.replace(c,"",1)
    for m in re.finditer(r"\\renewcommand\s*\{([^{}]+)\}",text):
        if m[1] not in (r"\WBTitle",r"\WBHeaderTitle",r"\contentsname"):
            return ["unclassified workbook preamble command"]
    for name,n in (("renewcommand",2),("hypersetup",1),("pagestyle",1),("thispagestyle",1),("WBChapter",2),("WBSection",2),("WBSubsection",2),("begin",1),("end",1)):
        text=replace_macro(text,name,n,None)
    text=re.sub(r"\\(?:documentclass|usepackage)(?:\s*\[[^][]*\])?\s*\{[^{}]+\}","",text)
    text=re.sub(r"\\(?:OSEMainSize|DSMainSize|WBTableOfContents|smallskip|medskip|bigskip|noindent|par|clearpage|newpage|relax)(?![A-Za-z@])","",text)
    return [] if not text.strip() else ["unclassified outside-problem content; manual review required"]

def generated_blocks(tex,style):
    text=uncomment(tex);masked=maskcode(text)
    out=[];spans=[]
    pat=re.compile(r"\\WBitem(?![a-zA-Z])") if style=="WBitem" else re.compile(r"\\begin\{"+re.escape(style)+r"\}")
    if style=="WBitem":
        for m in pat.finditer(masked):
            a=[];i=m.end()
            for _ in range(5):
                _,end=group(masked,i);val,rawend=group(text,i)
                if end!=rawend:raise ValueError("verbatim in a braced WBitem; use an environment")
                a.append(val);i=end
            k,space,title,folio,body=a
            out.append(dict(key=k,kind=None,body=body,folio=folio,label=title));spans.append((m.start(),i))
    else:
        endpat=re.compile(r"\\end\{"+re.escape(style)+r"\}")
        for m in pat.finditer(masked):
            a=[];i=m.end()
            for _ in range(3):
                val,i=group(text,i);a.append(val)
            e=endpat.search(masked,i)
            if not e:raise ValueError("unclosed "+style+" for "+a[0])
            if pat.search(masked,i,e.start()):raise ValueError("nested workbook block "+a[0])
            out.append(dict(key=a[0],kind=a[1],label=a[2],body=text[i:e.start()],folio=None));spans.append((m.start(),e.end()))
    outside=[];last=0
    for a,b in spans:
        outside.append(text[last:a]);last=b
    outside.append(text[last:])
    if not out:raise ValueError("no generated problem wrapper "+style)
    return out,"\n".join(outside)

def inputs(s):
    return [x[0] for x in TEX_INPUT.findall(maskcode(uncomment(s)))]

def assetpaths(s):
    return TEX_INPUT.findall(maskcode(uncomment(s)))

def normpath(p):return p.removesuffix(".tex").replace("\\","/")

def check_ds_special(latex,qs,shared):
    """Read peer-reviewed metadata (not extracted from answers), tie it back to
    independent question boundaries and actual problem-provided exhibits."""
    f=latex.parent/"docs"/"workbook-special-contexts.json"
    if not f.exists():return {"errors":[],"tasks_checked":0}
    data=json.loads(read(f));errs=[];tasks=data.get("tasks",[])
    expected={r.key for r in qs.values() if r.kind in ("experiment","design")}
    listed={x["key"] for x in tasks}
    if listed!=expected:errs.append("experiment/design metadata task keys mismatch")
    for x in tasks:
        k=x["key"]
        if k not in qs:continue
        r=qs[k]
        if x["type"]!=r.kind or x["sourcePrintSpan"]!=[r.first,r.last]:errs.append("experiment/design source metadata mismatch "+k)
        slim=re.sub(r"\s+","",uncomment(r.body))
        for ex in x.get("requiredExhibits",[]):
            if re.sub(r"\s+","",ex) not in slim:errs.append("missing required problem exhibit "+k+": "+ex)
    return {"errors":errs,"tasks_checked":len(tasks),"shared_hint_tasks":len(shared)}

def ds_map(latex):
    f=latex/"assets"/"cn3-figure-map.json"
    if not f.exists():return {}
    return {d["key"]:d for d in json.loads(read(f))["dependencies"]}

def captions(s):
    return re.findall(r"\\DSCaption\{([^{}]+)\}\{([^{}]+)\}",s)

def strip_attachment(s,asset,caption_id,label):
    """Exactly one standalone DS mapped asset+caption, no other text in its
    display group. If formatting differs, fail closed pending explicit review."""
    # Candidate generator provides one complete figure command (see README).
    p=re.escape(normpath(asset));c=re.escape(caption_id);l=re.escape(label)
    inc=r"\\input\{"+p+r"(?:\.tex)?\}"
    cap=r"\\DSCaption\{"+c+r"\}\{"+l+r"\}"
    # Accept the documented center/display wrappers or an unwrapped pair.
    inner=r"(?:\\centering\s*)?"+r"(?:\\scalebox\{[0-9.]+\}\{"+inc+r"\}|"+inc+r")\s*(?:\\par\s*)?"+cap+r"\s*(?:\\par\s*)?"
    pats=[r"\\par\s*\\smallskip\s*\{\s*\\centering\s*"+inc+r"\s*\\par\s*\}\s*"+cap+r"\s*",
          r"\\begin\{center\}\s*"+inner+r"\\end\{center\}",r"\\par\s*\{\s*"+inner+r"\}\s*",r"\{\s*"+inner+r"\}\s*",inner]
    for pat in pats:
        new,n=re.subn(pat,"",s)
        if n==1:return new,True
        if n>1:return s,False
    return s,False

def fingerprint(s):
    # Chinese answer leak screening; conservative long literal spans, not an NLP
    # guarantee. Strip TeX command names, comments, punctuation and spaces.
    s=maskcode(uncomment(s))
    s=re.sub(r"\\[A-Za-z@]+"," ",s)
    return "".join(re.findall(r"[\u3400-\u9fff]",s))

def leakage_candidates(ans,tables,question_text,candidate_text,width=30):
    # Do not emit any matched answer text, only owner IDs.
    if not candidate_text:return []
    out=[];allowed=set(question_text[i:i+width] for i in range(max(0,len(question_text)-width+1)))
    observed=set(candidate_text[i:i+width] for i in range(max(0,len(candidate_text)-width+1)))-allowed
    if not observed:return []
    for r in list(ans.values())+list(tables.values()):
        s=fingerprint(r.body)
        hits={s[i:i+width] for i in range(max(0,len(s)-width+1))}&observed
        if hits:out.append({"role":r.role,"key":r.key,"matches":len(hits)})
    return out

def inspect_pdf(path,keys,prefix,allowed_text,ans,tables,all_keys):
    # Only a generated PDF passed explicitly by operator. Require expected
    # wb destination prefix before extracting any visible text.
    import fitz
    failures=[];warn=[]
    with fitz.open(path) as doc:
        names=doc.resolve_names()
        all_keys=set(all_keys)
        group_names={'.'.join(k.split('.')[:i]) for k in all_keys for i in range(1,len(k.split('.')))}-all_keys
        actual=[k[len(prefix):] for k in names if k.startswith(prefix)]
        given=[k for k in actual if k in all_keys]
        unknown=sorted(set(actual)-all_keys-group_names-{"toc"})
        if unknown:failures.append("unclassified named PDF destinations: "+str(unknown[:20]))
        if not given:raise ValueError("PDF lacks generated-workbook anchor prefix; refusing to inspect it")
        if set(given)!=set(keys):failures.append("PDF key set mismatch: missing="+str(sorted(set(keys)-set(given)))+" extra="+str(sorted(set(given)-set(keys))))
        pp={}
        for k in keys:
            if prefix+k in names:
                page=names[prefix+k].get("page",-1)
                if not isinstance(page,int) or not 0<=page<len(doc):failures.append("invalid destination "+k)
                else:
                    pp[k]=page+1
                    pt=names[prefix+k].get("to")
                    rect=doc[page].rect
                    if pt and not(-1<=pt[0]<=rect.width+1 and -1<=pt[1]<=rect.height+1):
                        failures.append("destination coordinate out of physical page "+k)
        ordered=[(pp[k],-names[prefix+k].get("to",(0,0))[1]) for k in keys if k in pp]
        if ordered!=sorted(ordered):failures.append("PDF problem order differs from source order")
        outline=doc.get_toc(simple=False)
        otargets=[row[3].get("nameddest") for row in outline if len(row)>3]
        for k in keys:
            if otargets.count(prefix+k)!=1:failures.append("question bookmark missing/duplicated "+k)
        forbidden=[k for k in names if re.match(r"^(?:wb\.)?(?:a|answer|answerkey)\.",k)]
        if forbidden:failures.append("answer destination remains: "+str(forbidden[:10]))
        if doc.embfile_count():failures.append("embedded file exists")
        ocgs=doc.get_ocgs()
        if ocgs:failures.append("optional-content layers require review")
        alltext=[];links=0;marks=[]
        for i,p in enumerate(doc,1):
            txt=p.get_text()
            alltext.append(txt)
            if re.search(r"【(?:答案|解析|算法思想|参考实现)】",txt):marks.append(i)
            for l in p.get_links():
                links+=1
                if l["kind"]==fitz.LINK_GOTO:
                    if not (0<=l.get("page",-1)<len(doc)):
                        failures.append("invalid GoTo link on generated physical "+str(i))
                elif l["kind"]==fitz.LINK_NAMED:
                    if l.get("nameddest") not in names and l.get("name") not in names:
                        warn.append("unresolved named link on physical "+str(i))
        if marks:warn.append("answer-marker text on physical pages "+str(marks))
        visible="".join(re.findall(r"[\u3400-\u9fff]","".join(alltext)))
        screen=leakage_candidates(ans,tables,allowed_text,visible)
        return dict(sha256=hashfile(path),pages=len(doc),key_destinations=len(given),key_pages=pp,links=links,bookmarks=len(doc.get_toc()),failures=failures,warnings=warn,answer_text_candidates=screen)

def audit(latex,bank,generated=None,style="wbproblem",expected=None,pdf=None,prefix="wb.",sidecar=None,log=None,compiled_root=None):
    records,raw,_,_=source_records(latex)
    qs,ans,tables,figs,shared,summary=inspect_source(records,bank)
    report={"source":summary,"failures":list(summary["source_failures"]),"warnings":[]}
    if bank=="ds":
        special=check_ds_special(latex,qs,shared)
        report["source"]["special_metadata"]=special
        report["failures"]+=special["errors"]
    report["source"]["pages_sha256"]=hashtext("\n".join(p.name+":"+hashfile(p) for p in sorted((latex/"pages").glob("p[0-9][0-9][0-9].tex"))))
    if not generated:return report
    if expected is None:raise ValueError("independent --keys or --all required; do not trust generator's output as expectation")
    keys=list(qs) if expected=="ALL" else list(expected)
    if countdups(keys):raise ValueError("duplicate expected keys")
    if any(k not in qs for k in keys):raise ValueError("unknown expected key(s)")
    if keys!=[k for k in qs if k in set(keys)]:raise ValueError("expected keys must be in reviewed source order")
    source_tex=expand_snippets(read(generated),compiled_root or latex)
    report["generated_expanded_sha256"]=hashtext(source_tex)
    report["generated_entry_sha256"]=hashfile(generated)
    blocks,outside=generated_blocks(source_tex,style)
    emitted=[b["key"] for b in blocks]
    if emitted!=keys:
        report["failures"].append("generated key sequence differs: missing="+str(sorted(set(keys)-set(emitted)))+" extra="+str(sorted(set(emitted)-set(keys)))+" duplicates="+str(countdups(emitted)))
    if BAD.search(maskcode(uncomment(source_tex))):report["failures"].append("explicit answer role/anchor/macro survives in generated source")
    if ANSWER_TEXT.search(maskcode(uncomment(outside))):report["failures"].append("explicit answer heading outside problem")
    context=ds_context(latex,keys) if bank=="ds" else None
    contexts=[context] if context else []
    if context and (outside.count(context)!=1 or source_tex.index(context)>source_tex.index(r"\begin{"+style+"}{lab.1.")):
        report["failures"].append("lab1 shared given context missing/repeated/misordered")
    else:
        report["warnings"]+=outside_review(outside,contexts)
    maps=ds_map(latex) if bank=="ds" else {}
    original_caps=dict(captions(uncomment(raw))) if bank=="ds" else {}
    checked=[];allowed_text=[fingerprint(c) for c in contexts]
    for b in blocks:
        k=b["key"]
        if k not in qs:continue
        q=qs[k];body=b["body"];orig=q.body
        # Standalone OS figures belong to explicitly declared owner, not nearby question.
        for f in figs[k]:orig+="\n"+f.body
        m=maps.get(k)
        actual_files=[normpath(v) for v in assetpaths(body)]
        if m:
            asset=normpath(m["asset"]);cap=m["figure"]
            if actual_files.count(asset)!=1:report["failures"].append("mapped figure missing/duplicated for "+k)
            if captions(body).count((cap,original_caps.get(cap)))!=1:report["failures"].append("mapped figure caption missing/changed for "+k)
            body,ok=strip_attachment(body,asset,cap,original_caps.get(cap,""))
            if not ok:report["failures"].append("mapped figure wrapper needs independent review "+k)
            if m.get("inlineTable") and not any(x[0]==m["inlineTable"] for x in captions(body)):
                report["failures"].append("required blank table removed for "+k)
        if b["kind"] is not None and b["kind"]!=q.kind:report["failures"].append("wrong question type "+k)
        if q.kind not in ("experiment","design","programming"):
            num=k.rsplit(".",1)[-1]
            shown=re.findall(r"\d+",b["label"])
            if num.isdigit() and (not shown or int(shown[-1])!=int(num)):
                report["failures"].append("displayed original number mismatch "+k)
        if q.kind=="programming" and bank=="os" and k in ("ose.p4.m1.programming.001","ose.p4.m2.programming.001") and b["label"]!="程序设计题":
            report["failures"].append("unnumbered programming title changed "+k)
        if b["folio"] is not None and b["folio"] not in (str(q.first) if q.first==q.last else str(q.first)+"–"+str(q.last), str(q.first)+"-"+str(q.last)):
            report["failures"].append("printed range mismatch "+k)
        original_a=normalized(orig,bank);g=normalized(body,bank)
        omission=SAFE_OMISSION.get(k) if bank=="os" else None
        a=normalized(omission,bank) if omission else original_a
        if a!=g:
            report["failures"].append("source/body content mismatch "+k)
            detail={"first_difference_token":next((i for i,(x,y) in enumerate(zip(a.split(chr(31)),g.split(chr(31)))) if x!=y),min(len(a.split(chr(31))),len(g.split(chr(31)))))}
        else:detail={}
        allowed_text.append(fingerprint(omission if omission else q.body))
        for f in figs[k]:allowed_text.append(fingerprint(f.body))
        dependency_hashes={}
        for v in actual_files:
            srcpath=latex/(v+".tex")
            if not srcpath.resolve().is_relative_to(latex.resolve()):
                report["failures"].append("input path escapes corpus "+k);continue
            if srcpath.is_file():
                digest=hashlib.sha256(srcpath.read_bytes()).hexdigest()
                dependency_hashes[v]=digest
                target=(compiled_root or latex)/(v+".tex")
                if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
                    report["failures"].append("compiled asset differs from reviewed dependency "+k+": "+v)
            if not srcpath.is_file():
                report["failures"].append("missing TeX dependency "+k+": "+v)
            # Include only verified question assets; do not allow ordinary book pages.
            if not (v.startswith("assets/") or v.startswith("pages/figures/")):
                report["failures"].append("unexpected body input (manual policy required) "+k+": "+v)
        checked.append(dict(key=k,kind=q.kind,first=q.first,last=q.last,shared_hint_excluded=k in shared,
                            source_sha256=hashtext(original_a),expected_sha256=hashtext(a),generated_sha256=hashtext(g),permitted_safety_omission=bool(omission),preserved_existing_omission=k in EXISTING_SAFETY_OMISSIONS,detached_figures=len(figs[k]),mapped_figure=m["figure"] if m else None,content_equal=a==g,dependency_hashes=dependency_hashes,**detail))
    report.update(expected=len(keys),generated=len(blocks),items=checked,exact_normalized_matches=sum(x["content_equal"] and not x["permitted_safety_omission"] for x in checked),validated_matches=sum(x["content_equal"] for x in checked),approved_safety_omissions=[x["key"] for x in checked if x["content_equal"] and x["permitted_safety_omission"]],preserved_existing_safety_omissions=[x["key"] for x in checked if x["content_equal"] and x["preserved_existing_omission"]],shared_given_contexts=len(contexts))
    allowed="".join(allowed_text)
    report["source_answer_text_candidates"]=leakage_candidates(ans,tables,allowed,fingerprint(outside))
    if sidecar:
        data=json.loads(read(sidecar))
        if isinstance(data,dict):data=data.get("questions",data.get("items",data.get("entries",[])))
        sk=[x["key"] for x in data]
        if sk!=keys:report["failures"].append("generator sidecar key order does not match independent expected order")
        for item in data:
            k=item["key"]
            if k not in qs:continue
            q=qs[k]
            if item.get("first",q.first)!=q.first or item.get("last",q.last)!=q.last:
                report["failures"].append("sidecar folio mismatch "+k)
            if item.get("kind",item.get("type",q.kind))!=q.kind:report["failures"].append("sidecar type mismatch "+k)
            if item.get("linked_extra_figures",len(figs[k]))!=len(figs[k]):report["failures"].append("sidecar figure count mismatch "+k)
            if bank=="os" and bool(item.get("explicit_safety_omission",False))!=(k in SAFE_OMISSION or k in EXISTING_SAFETY_OMISSIONS):
                report["failures"].append("sidecar safety omission status mismatch "+k)
            chk=next((x for x in checked if x["key"]==k),{})
            for asset in item.get("assets",[]):
                if not isinstance(asset,dict) or "asset" not in asset:continue
                v=normpath(asset["asset"])
                if v not in chk.get("dependency_hashes",{}):report["failures"].append("sidecar dependency not emitted "+k+": "+v)
                elif asset.get("sha256") and asset["sha256"].lower()!=chk["dependency_hashes"][v].lower():
                    report["failures"].append("sidecar dependency hash mismatch "+k+": "+v)
    if pdf:
        p=inspect_pdf(pdf,keys,prefix,allowed,ans,tables,qs)
        report["pdf"]=p
        report["failures"]+=p["failures"];report["warnings"]+=p["warnings"]
    if log:
        l=read(log)
        for pattern,name in [(r"destination with the same identifier|duplicate (?:ignored|destination)", "duplicate destination"),
                             (r"There were undefined references|Reference .* undefined|undefined citations", "undefined references"),
                             (r"Missing character:", "missing glyph")]:
            if re.search(pattern,l,re.I):report["failures"].append("compile log: "+name)
        if re.search(r"Overfull \\[hv]box",l):report["warnings"].append("compile log: overfull box requires visual review")
    report["review_required"]=bool(report["warnings"] or report["source_answer_text_candidates"] or report.get("pdf",{}).get("answer_text_candidates"))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--latex",type=Path,required=True,help="reviewed source project latex directory (not original scan)")
    p.add_argument("--bank",choices=["os","ds"],required=True)
    p.add_argument("--generated",type=Path)
    p.add_argument("--style",default="wbproblem",help="wrapper env {key}{kind}{label}, or legacy WBitem macro")
    e=p.add_mutually_exclusive_group();e.add_argument("--keys",nargs="+");e.add_argument("--all",action="store_true")
    p.add_argument("--sidecar",type=Path);p.add_argument("--pdf",type=Path,help="compiled WORKBOOK only; must contain key destination prefix")
    p.add_argument("--prefix",default="wb.");p.add_argument("--log",type=Path);p.add_argument("--compiled-root",type=Path);p.add_argument("--json",type=Path)
    a=p.parse_args()
    r=audit(a.latex,a.bank,a.generated,a.style,"ALL" if a.all else a.keys,a.pdf,a.prefix,a.sidecar,a.log,a.compiled_root)
    out=json.dumps(r,ensure_ascii=False,indent=2)
    if a.json:a.json.write_text(out+"\n",encoding="utf-8")
    # Reports emitted keys and verdict, not source or answer text.
    print(json.dumps({k:v for k,v in r.items() if k!="items"},ensure_ascii=False,indent=2))
    sys.exit(1 if r["failures"] else 2 if r.get("review_required") else 0)

if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError) as exc:sys.exit("QA ERROR: "+str(exc))








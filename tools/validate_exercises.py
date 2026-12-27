#!/usr/bin/env python3
"""Build and validate the source index; no PDF reading or OCR. Python 3.9+."""
from __future__ import annotations
import argparse,json,re,sys
from collections import Counter
from pathlib import Path
TOKEN=re.compile(r'\\(?:(begin)\{(question|answer|answerkey|questionfigure)\}\{([^{}\s]+)\}(?:\{([^{}\s]+)\})?|(end)\{(question|answer|answerkey|questionfigure)\}|(OSEAnswerCell)\{([^{}\s]+)\})')
KEY=re.compile(r'[a-z][a-z0-9]*(?:\.[a-z0-9]+)+')
TYPE=re.compile(r'[a-z][a-z0-9-]*')
def no_comment(line:str)->str:
    for m in re.finditer('%',line):
        esc=len(line[:m.start()])-len(line[:m.start()].rstrip('\\'))
        if esc%2==0:return line[:m.start()]
    return line
def collect(base,first,last,require_paired):
    rec=[]; tables=[]; by_key={}; pairs={}; keys={}; cells={}; active=None; figure=None; assets=[]
    for page in range(first,last+1):
        path=base/f'p{page:03}.tex'
        for n,line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
            for m in TOKEN.finditer(no_comment(line)):
                loc={'folio':page,'line':n,'column':m.start()+1}
                if m[1]:
                    role,key,kind=m[2],m[3],m[4]
                    if role=='questionfigure':
                        if figure is not None or not KEY.fullmatch(key):raise ValueError(f'{loc}: nested figure or invalid owner {key}')
                        figure={'role':role,'key':key,'start':loc};assets.append(figure);rec.append(figure);continue
                    if figure is not None:raise ValueError(f'{loc}: role opens inside detached figure')
                    if active is not None:raise ValueError(f'{loc}: nested {role} inside {active["key"]}')
                    if not KEY.fullmatch(key) or (role!='answerkey' and (not kind or not TYPE.fullmatch(kind))):raise ValueError(f'{loc}: invalid {role} key/type {key} {kind}')
                    if role=='answerkey' and kind:raise ValueError(f'{loc}: answerkey should take one argument')
                    group=(role,key)
                    if group in keys:raise ValueError(f'{loc}: duplicate {group}')
                    keys[group]=loc;active={'role':role,'key':key,'type':kind,'start':loc}
                    if role=='question':by_key[key]=active
                    elif role=='answer':pairs[key]=active
                    else:active['cells']=[];tables.append(active)
                    rec.append(active)
                elif m[5]:
                    if m[6]=='questionfigure':
                        if not figure:raise ValueError(f'{loc}: figure not open')
                        figure['end']=loc;figure=None;continue
                    if not active or active['role']!=m[6]:raise ValueError(f'{loc}: unmatched end {m[6]}')
                    active['end']=loc;active=None
                else:
                    key=m[8]
                    if not active or active['role']!='answerkey':raise ValueError(f'{loc}: answer cell outside answerkey')
                    if key in cells:raise ValueError(f'{loc}: duplicate answer cell {key}')
                    cells[key]=loc;active['cells'].append({'key':key,'at':loc})
    if figure:raise ValueError('unclosed questionfigure')
    if active:raise ValueError(f'unclosed {active["role"]} {active["key"]}')
    if require_paired:
        for item in assets:
            if item['key'] not in by_key:raise ValueError(f'orphan figure: {item["key"]}')
        for key in pairs:
            if key not in by_key or pairs[key]['type']!=by_key[key]['type']:raise ValueError(f'unmatched answer or inconsistent type {key}')
        for key in cells:
            if key not in by_key:raise ValueError(f'answer cell without question: {key}')
        both=set(cells)&set(pairs)
        if both:raise ValueError('answer duplicated in table and text: '+str(sorted(both)))
    return {'format':'ose-source-index-v1','page_range':[first,last],'question_count':len(by_key),'answer_count':len(pairs),'answer_table_count':len(tables),'table_answer_count':len(cells),'detached_figure_count':len(assets),'questions_without_explicit_answer':sorted(set(by_key)-set(cells)-set(pairs)),'records':rec}
def main():
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--pages',type=Path,default=root/'latex/pages');p.add_argument('--first',type=int,default=1);p.add_argument('--last',type=int,default=228);p.add_argument('--json',type=Path);p.add_argument('--require-all-answers',action='store_true',help='fail on any question without inline or table answer');p.add_argument('--allow-external-answers',action='store_true',help='only for closed partial segments')
    a=p.parse_args();result=collect(a.pages,a.first,a.last,not a.allow_external_answers)
    if a.require_all_answers and result['questions_without_explicit_answer']:raise ValueError('missing answers: '+str(result['questions_without_explicit_answer']))
    if a.json:a.json.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('questions=%d inline_answers=%d answer_tables=%d table_answers=%d cross_folio=%d unmatched_questions=%d'% (result['question_count'],result['answer_count'],result['answer_table_count'],result['table_answer_count'],sum(x['start']['folio']!=x['end']['folio'] for x in result['records']),len(result['questions_without_explicit_answer'])))
if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as exc:sys.exit(str(exc))
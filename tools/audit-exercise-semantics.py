from pathlib import Path
import argparse,collections,json,re
p=argparse.ArgumentParser(description='Audit semantic exercise boundaries and question/answer keys in the original page-wise LaTeX; no OCR / PDF parsing.')
p.add_argument('latex',type=Path);p.add_argument('--expect-pages',type=int,required=True);p.add_argument('--json',type=Path);p.add_argument('--allow-incomplete',action='store_true');args=p.parse_args();files=[args.latex/'pages'/f'p{i:03}.tex' for i in range(1,args.expect_pages+1)]
rx=re.compile(r'(?<!\\)\\(begin|end)\{(question|answer|answerkey|questionfigure)\}(?:\{([^{}\r\n]+)\})?(?:\{([^{}\r\n]+)\})?')
records=[];current=None;issues=[];missing=[]
for i,f in enumerate(files,1):
 if not f.is_file():missing.append(i);continue
 s=f.read_text(encoding='utf-8-sig');last=0
 for m in rx.finditer(s):
  linestart=s.rfind('\n',0,m.start())+1
  if re.search(r'(?<!\\)%',s[linestart:m.start()]):continue
  if current:current['body']+=s[last:m.start()]
  op,role,key,kind=m.groups();ln=s.count('\n',0,m.start())+1
  if op=='begin':
   if current:issues.append(['nested',i,ln,key,current['key']])
   if not key or (role in ('question','answer') and not kind):issues.append(['missing-args',i,ln,role,key])
   current={'role':role,'key':key,'type':kind,'start_page':i,'start_line':ln,'body':''}
  else:
   if not current or role!=current['role']:issues.append(['unmatched-close',i,ln,role])
   else:
    current.update(end_page=i,end_line=ln);records.append(current);current=None
  last=m.end()
 if current:current['body']+=s[last:]+'\n'
if current:issues.append(['unclosed',current['start_page'],current['key']]);
counts=collections.Counter(x['role'] for x in records);types=collections.Counter(x['type'] for x in records if x['role']=='question');by=collections.Counter((x['role'],x['key']) for x in records);duplicates=[list(k)+[n] for k,n in by.items() if n>1];questions={x['key'] for x in records if x['role']=='question'};answers={x['key'] for x in records if x['role']=='answer'};cells=[m.group(1) for x in records if x['role']=='answerkey' for m in re.finditer(r'\\OSEAnswerCell\{([^{}]+)\}',x['body'])];cell_count=collections.Counter(cells);figs={x['key'] for x in records if x['role']=='questionfigure'};unmatched_q=sorted(questions-(answers|set(cells)));unmatched_a=sorted((answers|set(cells))-questions);cross=sum(x['start_page']!=x['end_page'] for x in records);r={'source_pages':args.expect_pages-len(missing),'expected_pages':args.expect_pages,'missing_pages':missing,'counts':counts,'question_types':types,'cross_page_environments':cross,'duplicate_role_keys':duplicates,'unmatched_question_keys':unmatched_q,'unmatched_answer_keys':unmatched_a,'answer_cells':len(cells),'duplicate_answer_cells':[k for k,v in cell_count.items() if v>1],'orphan_questionfigures':sorted(figs-questions),'boundary_errors':issues}
if args.json:args.json.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(r,ensure_ascii=True));
if not args.allow_incomplete and (issues or missing or duplicates or unmatched_a or figs-questions or any(v>1 for v in cell_count.values())):raise SystemExit(1)

"""Validate an OS workbook *generated PDF* against its source manifest, optionally install it."""
import argparse, json, re, hashlib, shutil, sys
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[1]
LABEL={'all':'做题本','review':'做题本四部分样张','sample':'做题本样张','selected':'做题本选编'}
TITLE='计算机操作系统习题与考研真题解析（慕课版）'

REPO='https://github.com/ai-npee/computer-operating-systems-mooc-exercises'
QQ='https://qm.qq.com/q/saxNRxmHaC'
def verify_info(doc,issues):
    """Verify the shared information leaf, including the actual rendered QR payload."""
    import cv2
    import numpy as np
    pg=doc[0]; plain=''.join(pg.get_text().split())
    for chunk in ('开源信息与交流','GitHub源码','QQ群号：496182293',REPO,QQ):
        if chunk not in plain:issues.append('missing information text: '+chunk)
    dest=[x for x in pg.get_links() if x['kind']==fitz.LINK_URI]
    uri=[x.get('uri','') for x in dest]
    if uri.count(REPO)<1 or uri.count(QQ)<2 or set(uri)!={REPO,QQ}:issues.append('information page URI set mismatch')
    for link in dest:
        if link['from'].is_empty or not pg.rect.contains(link['from']):issues.append('information link geometry outside page')
    # Decode the actual compiled QR, never a placeholder, screenshot or independently regenerated code.
    sample=pg.get_pixmap(dpi=270,alpha=False,colorspace=fitz.csGRAY)
    gray=np.frombuffer(sample.samples,dtype=np.uint8).reshape(sample.height,sample.width)
    payload,points,_=cv2.QRCodeDetector().detectAndDecode(gray)
    if payload!=QQ or points is None:
        issues.append('rendered QR payload mismatch')
    else:
        pts=points.reshape(-1,2)
        qr=fitz.Rect(float(pts[:,0].min())*pg.rect.width/sample.width,
                     float(pts[:,1].min())*pg.rect.height/sample.height,
                     float(pts[:,0].max())*pg.rect.width/sample.width,
                     float(pts[:,1].max())*pg.rect.height/sample.height)
        if not any(x.get('uri')==QQ and x['from'].contains(qr) for x in dest):
            issues.append('QR not enclosed by a clickable QQ link')
    for drawing in pg.get_drawings():
        if not pg.rect.contains(drawing['rect']):
            issues.append('information vector drawing outside page')
    outline=[r for r in doc.get_toc() if r[1]=='开源信息与交流']
    if len(outline)!=1 or outline[0][2]!=1:issues.append('missing information bookmark at first page')
    return len(dest)

def validate(pdf,index):
    rows=json.loads(index.read_text(encoding='utf-8'));keys=[k['key'] for k in rows];issues=[]
    with fitz.open(pdf) as d:
        names=d.resolve_names();toc=d.get_toc(simple=False);links=0
        external=verify_info(d,issues)
        if names.get('page.1',{}).get('page')!=1 or names.get('opensource.info.0',{}).get('page')!=0:
            issues.append('information anchor and original logical page anchor do not map to physical pages 1/2')
        for n in range(1,len(d)):
            if names.get(f'page.{n}',{}).get('page')!=n:
                issues.append(f'original logical page {n} lost its shifted physical anchor')
        labels=d.get_page_labels()
        if not any(x['startpage']==1 and x['firstpagenum']==1 and x.get('style')=='D' for x in labels):
            issues.append('logical page labels do not begin at original page 1')
        a={s for s in names if re.fullmatch(r'wb\.ose\.p[1-4]\.(?:c\d{2}|[em][12])\.[a-z]+\.\d{3}',s)}
        if a!={'wb.'+x for x in keys}: issues.append('question target set mismatch')
        if len(keys)!=len(set(keys)):issues.append('duplicate manifest keys')
        bookmarks=[r for r in toc if r[0]==3]
        if len(bookmarks)!=len(rows):issues.append('question bookmark count mismatch')
        for row,(level,text,physical,view) in zip(rows,bookmarks):
            name='wb.'+row['key'];pg=names.get(name,{}).get('page',-2)
            # Named destinations may be exposed directly as GoTo or with nameddest.
            if physical!=pg+1 or text.strip()!=(row['label'] or '程序设计题'):issues.append('bookmark mismatched '+row['key'])
        for i,pg in enumerate(d):
            text=''.join(pg.get_text().split())
            if any(s in text for s in ['【参考答案】','【答案】','【解析】','参考答案与解析','参考答案与评分标准']):issues.append(f'answer marker on page {i+1}')
            for l in pg.get_links():
                links+=1
                if i==0 and l['kind']==fitz.LINK_URI and l.get('uri') in (REPO,QQ): continue
                if l['kind']==fitz.LINK_GOTO and 0<=l['page']<len(d): continue
                if l['kind']==fitz.LINK_NAMED and l.get('nameddest',l.get('name','')) in names: continue
                issues.append(f'bad link on {i+1}')
            if pg.get_images():issues.append(f'non-vector asset on {i+1}')
            for box in pg.get_text('blocks'):
                if not fitz.Rect(box[:4]) in pg.rect+(-0.5,-0.5,0.5,0.5):issues.append(f'text outside page {i+1}')
        if not (d.get_toc() and 'wb.toc' in names and names['wb.toc']['page']==1):issues.append('no TOC/target on physical page 2')
        print(len(rows),'questions,',len(d),'pages,',len(toc),'bookmarks,',links-external,'internal links,',external,'information URI links, SHA256',hashlib.sha256(pdf.read_bytes()).hexdigest())
    if issues:raise ValueError('; '.join(issues[:12]))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--profile',choices=LABEL,required=True);p.add_argument('--pdf',type=Path,required=True);p.add_argument('--install',action='store_true');a=p.parse_args()
    validate(a.pdf,ROOT/'latex/workbook'/(a.profile+'-index.json'))
    if a.install:
        out=ROOT/'dist'/('['+LABEL[a.profile]+'] '+TITLE+'.pdf');out.parent.mkdir(exist_ok=True)
        tmp=out.with_suffix('.tmp.pdf')
        try:shutil.copyfile(a.pdf,tmp);tmp.replace(out)
        finally:
            if tmp.exists():tmp.unlink()
        print(out)
if __name__=='__main__': main()

"""Annual company-scoped draft/final reports with numbered-point risk summaries.
Uploaded historical PDFs are verified when supplied and never modified.
"""
import hashlib,html,json,sys,os,base64,re,math,textwrap
from collections import OrderedDict,Counter
from datetime import date
from io import BytesIO
from pathlib import Path
from pypdf import PdfReader,PdfWriter
from reportlab import rl_config
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,PageBreak,Image,Table
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4,landscape
from pypdf.annotations import Link
from pypdf.generic import Fit


# Binary JPEG streams avoid ASCII85 encoding overhead in photo-heavy reports.
rl_config.useA85=0

def styled_text(value,styles=None):
    text=str(value or 'Not recorded')
    runs=[]
    for item in (styles if isinstance(styles,list) else [])[:5000]:
        if not isinstance(item,dict):continue
        start,end=item.get('start'),item.get('end')
        if type(start)!=int or type(end)!=int or not 0<=start<end or start>=len(text):continue
        runs.append(dict(item,start=start,end=min(end,len(text))))
    points=sorted({0,len(text),*(r['start'] for r in runs),*(r['end'] for r in runs)})
    parts=[]
    for start,end in zip(points,points[1:]):
        active=[r for r in runs if r['start']<=start and r['end']>=end]
        tags=[tag for key,tag in [('bold','b'),('italic','i'),('underline','u')] if any(r.get(key) is True for r in active)]
        parts.append(''.join('<'+t+'>' for t in tags)+html.escape(text[start:end]).replace('\n','<br/>')+''.join('</'+t+'>' for t in reversed(tags)))
    return ''.join(parts)

def paragraph(value,style,text_styles=None):
    return Paragraph(styled_text(value,text_styles),style)

def evidence_image(item,compact=False):
    value=item.get('dataUrl') or item.get('url') or ''
    if value.startswith('data:image/'):
        stream=BytesIO(base64.b64decode(value.split(',',1)[1]))
    elif value.startswith('/audit/uploads/'):
        root=Path(os.environ['AUDIT_UPLOAD_ROOT']).resolve();candidate=(root/value[len('/audit/uploads/'):].split('?',1)[0]).resolve()
        if not candidate.is_relative_to(root):raise ValueError('Invalid evidence path')
        stream=str(candidate)
    elif value.startswith('/audit/evidence/'):
        root=Path(__file__).resolve().parent
        if not (root/'audit').exists():root=root.parent
        stream=str(root/value.lstrip('/').split('?',1)[0])
    else:return None
    if compact:
        from PIL import Image as PILImage,ImageOps
        with PILImage.open(stream) as original:
            original.thumbnail((1200,1200))
            photo=ImageOps.exif_transpose(original).convert('RGB');compressed=BytesIO();photo.save(compressed,format='JPEG',quality=78);compressed.seek(0);stream=compressed
    img=Image(stream);scale=min(450/img.imageWidth,430/img.imageHeight,1)
    img.drawWidth=img.imageWidth*scale;img.drawHeight=img.imageHeight*scale
    return img

# Only numbered observation lines count; image references, dates, bullets and
# recommendation numbers in other fields never contribute to this measure.
POINT_PATTERN=re.compile(r'^\s*(\d{1,3})[.)]\s+',re.M)
RISK_ORDER=['Critical','High','Medium','Low','Unrated']
RISK_COLOURS={'Critical':'#ad2831','High':'#fa4e32','Medium':'#22bd44','Low':'#4385ba','Unrated':'#7c8790'}
INK=colors.HexColor('#193d2d')

def numbered_points(value):
    return len(POINT_PATTERN.findall(str(value or '')))

def report_summary(entries):
    groups=OrderedDict();totals=Counter();unnumbered=0
    for e in entries:
        dept=e.get('department') or 'Unassigned';risk=e.get('priority') if e.get('priority') in RISK_ORDER else 'Unrated'
        group=groups.setdefault(dept,dict(department=dept,total=0,sections=0,unnumbered=0,risks=Counter(),highest='Unrated'))
        count=numbered_points(e.get('finding'));group['sections']+=1;group['total']+=count;group['risks'][risk]+=count;totals[risk]+=count
        if not count:group['unnumbered']+=1;unnumbered+=1
        if count and RISK_ORDER.index(risk)<RISK_ORDER.index(group['highest']):group['highest']=risk
    return dict(points=sum(totals.values()),sections=len(entries),departments=list(groups.values()),risks=totals,unnumbered=unnumbered)

def annual_year(payload,entries):
    years={str(e.get('auditYear')) for e in entries if e.get('auditYear')}
    year=str(payload.get('reportYear') or payload.get('auditYear') or (next(iter(years)) if len(years)==1 else ''))
    if not year:
        match=re.search(r'\b(\d{4})\b',str((payload.get('reportSettings') or {}).get('auditReportTitle') or ''))
        year=match[1] if match else str(date.today().year)
    if not re.fullmatch(r'\d{4}',year) or any(y!=year for y in years):raise ValueError('Export one report year at a time.')
    return year

def section_title(entry):
    dept=str(entry.get('department') or 'Unassigned')
    area=str(entry.get('area') or '').strip();reference=str(entry.get('reference') or '').strip()
    lines=[line.strip() for line in str(entry.get('finding') or '').splitlines() if line.strip()]
    first=next((line for line in lines if POINT_PATTERN.match(line)),lines[0] if lines else 'Observation')
    first=POINT_PATTERN.sub('',first,count=1);first=re.split(r'\(?\bimages?\s*#?\s*\d',first,flags=re.I)[0].strip(' .:-(')
    first=re.split(r'\.\s+',first,maxsplit=1)[0]
    label=next((s for s in [reference,area] if s and s.casefold() not in [dept.casefold(),'general','audit observation','sop compliance']), '')
    if label and first and label.casefold() not in first.casefold():first=label+' - '+first
    return textwrap.shorten(first or label or 'Observation',width=95,placeholder='...')

def source_integrity(payload,entries):
    report=payload.get('sourceReport')
    if not report:return
    raw=(Path(payload['sourceDirectory'])/'original.pdf').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=report['sha256']:raise ValueError('Source PDF checksum mismatch')
    if len(PdfReader(BytesIO(raw)).pages)!=report['pageCount']:raise ValueError('Source PDF page count mismatch')
    originals=[e for e in entries if (e.get('sourceReport') or {}).get('sha256')==report['sha256']]
    expected={f"oban_{report['year']}_issue_{i:02d}" for i in range(1,report['issueCount']+1)}
    if {e['id'] for e in originals}!=expected:raise ValueError('Imported report sections are missing or duplicated')
    for e in originals:
        src=e['sourceReport'];baseline=[e.get('department'),e.get('priority'),e.get('finding'),e.get('impact'),src.get('originalRecommendation'),src.get('managementResponse')]
        digest=hashlib.sha256(json.dumps(baseline,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        if digest!=report['sectionHashes'][e['id']]:raise ValueError('Imported source narrative failed verification')

def get_logo():
    return next((p for p in [Path(__file__).resolve().parent/'public/agrinexus-logo.jpeg',Path(__file__).resolve().parent.parent/'public/agrinexus-logo.jpeg',Path.cwd()/'public/agrinexus-logo.jpeg'] if p.is_file()),None)

def furniture(c,width,height,company,year,draft,settings,page_number=None):
    c.saveState();c.setFillColor(INK);c.setFont('Helvetica-Oblique',9)
    c.drawString(55,height-34,company);c.drawRightString(width-88,height-34,settings.get('auditConfidentiality') or 'Private & Confidential')
    c.setStrokeColor(colors.HexColor('#65796b'));c.setLineWidth(.6);c.line(55,height-45,width-55,height-45);c.line(55,43,width-55,43)
    logo=get_logo()
    if logo:
        c.drawImage(str(logo),width-78,height-40,23,23,mask='auto',preserveAspectRatio=True);c.drawImage(str(logo),55,13,22,22,mask='auto',preserveAspectRatio=True)
    c.setFont('Helvetica-Bold',9);c.setFillColor(colors.HexColor('#b7433d') if draft else INK)
    c.drawCentredString(width/2,25,'DRAFT - FOR REVIEW ONLY' if draft else f'{year} FINALISED AUDIT REPORT')
    if page_number is not None:c.drawRightString(width-55,25,str(page_number))
    c.restoreState()

def report_cover(c,company,year,draft,settings):
    width,height=A4;green=colors.HexColor('#183f2b');gold=colors.HexColor('#deb548')
    c.saveState();c.setFillColor(colors.white);c.rect(0,0,width,height,fill=1,stroke=0)
    logo=get_logo()
    if logo:c.drawImage(str(logo),57,height-119,42,57,mask='auto',preserveAspectRatio=True,anchor='c')
    c.setFillColor(colors.HexColor('#bd372a') if draft else green);c.rect(width-115,height-95,58,22,fill=1,stroke=0)
    c.setFillColor(colors.white);c.setFont('Helvetica-Bold',8);c.drawCentredString(width-86,height-88,'D R A F T' if draft else 'F I N A L')
    c.setFillColor(gold);c.setFont('Helvetica-Bold',9);c.drawString(57,height-216,'I N T E R N A L   A U D I T   R E P O R T')
    name=company.title();name=re.sub(r'\bJb\b','JB',name)
    parts=re.split(r'\s+(?=\S+\s+Plantation$)',name,maxsplit=1)
    if len(parts)==1:parts=textwrap.wrap(name,width=24,break_long_words=False) or [name]
    font=39
    while max(c.stringWidth(line,'Helvetica-Bold',font) for line in parts)>width-114:font-=1
    c.setFillColor(green);c.setFont('Helvetica-Bold',font)
    for i,line in enumerate(parts):c.drawString(57,height-267-i*(font+6),line)
    # Retain configured report details in the white area, above the diagonal.
    y=height-267-len(parts)*(font+6)-18;c.setFont('Helvetica',9)
    for label,key in [('Location','auditLocation'),('Period start','auditPeriodStart'),('Period end','auditPeriodEnd'),('Issue date','auditIssueDate')]:
        if settings.get(key) and (not draft or key!='auditIssueDate'):
            value=label+': '+str(settings[key]);size=9
            while c.stringWidth(value,'Helvetica',size)>width-114:size-=.25
            c.setFont('Helvetica',size);c.drawString(57,y,value);y-=15
    path=c.beginPath();path.moveTo(0,0);path.lineTo(width,0);path.lineTo(width,438);path.lineTo(0,185);path.close();c.setFillColor(gold);c.drawPath(path,fill=1,stroke=0)
    path=c.beginPath();path.moveTo(0,0);path.lineTo(width,0);path.lineTo(width,421);path.lineTo(0,168);path.close();c.setFillColor(green);c.drawPath(path,fill=1,stroke=0)
    c.setFillColor(colors.white);c.setFont('Helvetica-BoldOblique',55);c.drawRightString(width-57,107,year)
    prepared='Prepared by '+str(settings.get('auditPreparedBy') or 'Agrinexus International')
    conf=str(settings.get('auditConfidentiality') or 'Private & Confidential')+(' · For review only' if draft else ' · Finalised report')
    for y,value in [(78,prepared),(62,conf)]:
        size=9
        while c.stringWidth(value,'Helvetica',size)>width-114:size-=.25
        c.setFont('Helvetica',size);c.drawRightString(width-57,y,value)
    c.restoreState()

def image_references(line,maximum):
    numbers=[]
    for match in re.findall(r'\bimages?\s*#?\s*(\d+(?:\s*(?:[,/&–—-]|and|to)\s*#?\s*\d+)*)',line,re.I):
        for part in re.split(r'[,/&]|\band\b',match):
            bounds=[int(n) for n in re.findall(r'\d+',part)]
            if bounds:numbers.extend(range(max(1,bounds[0]),min(maximum,bounds[-1])+1))
    return list(dict.fromkeys(numbers))

def append_image_grid(story,indexed_images,styles,prefix='Image'):
    cells=[];continuations=[];column=(A4[0]-110)/2
    for number,item in indexed_images:
        img=evidence_image(item,compact=True)
        if not img:raise ValueError('An evidence image is missing or unsupported.')
        scale=min(1,(column-22)/img.drawWidth,190/img.drawHeight);img.drawWidth*=scale;img.drawHeight*=scale;img.hAlign='CENTER'
        description=str(item.get('description') or '').strip();label=f'{prefix} {number}'
        pre='' if re.match(r'^'+re.escape(prefix)+r'\s*'+str(number)+r'\b',description,re.I) else label+(' - ' if description else '')
        marks=[dict(mark,start=mark['start']+len(pre),end=mark['end']+len(pre)) for mark in item.get('descriptionStyles') or []]
        caption=paragraph(pre+description,styles['Caption'],marks)
        if caption.wrap(column-12,10000)[1]>420:
            parts=caption.split(column-12,420);caption=parts[0];continuations.extend([paragraph(label+' comment (continued)',styles['Heading3']),*parts[1:]])
        cells.append([img,caption])
    for start in range(0,len(cells),2):
        row=cells[start:start+2]
        # Split between rows only: a photo and its caption must remain together.
        story.append(Table([row],colWidths=[column]*len(row),hAlign='CENTER',style=[('ALIGN',(0,0),(-1,-1),'CENTER'),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
    story.extend(continuations)

def append_finding(story,e,styles):
    evidence=e.get('observationImages') or ([dict(url=e.get('photoUrl'),dataUrl=e.get('photoDataUrl'),name=e.get('photoName'))] if e.get('photoUrl') or e.get('photoDataUrl') else [])
    story.append(paragraph('Observations / Findings',styles['Heading3']));matched=set();offset=0
    for line in str(e.get('finding') or 'Not recorded.').split('\n'):
        marks=[dict(mark,start=max(0,mark['start']-offset),end=min(len(line),mark['end']-offset)) for mark in e.get('findingStyles') or []];offset+=len(line)+1
        if not line.strip():continue
        refs=image_references(line,len(evidence));point=paragraph(line,styles['Body'],marks)
        if refs:point.keepWithNext=True
        story.append(point)
        if refs:append_image_grid(story,[(n,evidence[n-1]) for n in refs],styles);matched.update(refs)
    extra=[(n,item) for n,item in enumerate(evidence,1) if n not in matched]
    if extra:
        heading=paragraph('Additional evidence',styles['Heading3']);heading.keepWithNext=True;story.append(heading);append_image_grid(story,extra,styles)
    story.extend([paragraph('Impact',styles['Heading3']),paragraph(e.get('impact') or 'Not recorded.',styles['Body'],e.get('impactStyles'))])
    src=e.get('sourceReport') or {};original_recommendation=src.get('originalRecommendation')
    if original_recommendation or not e.get('actions'):
        story.extend([paragraph('Recommendation',styles['Heading3']),paragraph(original_recommendation or e.get('recommendation') or 'Not recorded.',styles['Body'],e.get('recommendationStyles'))])
    if src:
        story.extend([paragraph('Original management response',styles['Heading3']),paragraph(src.get('managementResponse') or 'Not recorded.',styles['Body']),paragraph('Original timeline: '+str(src.get('timeline') or 'Not recorded.'),styles['Body'])])
        for table in src.get('tables') or []:
            rows=table.get('rows') or []
            if not rows:continue
            count=max(len(row) for row in rows);data=[[paragraph(cell,styles['Small']) for cell in row]+['']*(count-len(row)) for row in rows]
            story.append(Table(data,colWidths=[(A4[0]-110)/count]*count,repeatRows=1,splitInRow=1,style=[('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#ccd5cc'))]))
    for n,a in enumerate(e.get('actions') or [],1):
        story.extend([paragraph(f'Recommendation {n}',styles['Heading3']),paragraph(a.get('description'),styles['Body'],a.get('descriptionStyles')),paragraph('Responsible person: '+str(a.get('owner') or 'Not assigned')+' | Email: '+str(a.get('email') or 'Not assigned')+' | Due: '+str(a.get('dueDate') or 'Not set')+' | Status: '+str(a.get('status') or 'Open'),styles['Body'])])
        for event in a.get('reopenHistory') or []:
            before=event.get('from') or {};after=event.get('to') or {}
            label='Automatically closed' if event.get('type')=='auto-closed' else 'Reopened / reassigned'
            story.extend([paragraph(label+' | '+event.get('actor','')+' | '+event.get('at',''),styles['Heading3']),paragraph(event.get('reason'),styles['Body']),paragraph('Status: '+before.get('status','')+' to '+after.get('status','')+' | Assignee: '+before.get('owner','')+' to '+after.get('owner','')+' | Due: '+before.get('dueDate','')+' to '+after.get('dueDate',''),styles['Body'])])
        for reply in a.get('responses') or []:
            story.extend([paragraph('Corrective action by '+str(reply.get('author') or '')+' | '+str(reply.get('createdAt') or '')+' | Status: '+str(reply.get('status') or ''),styles['Heading3']),paragraph(reply.get('text'),styles['Body'],reply.get('textStyles'))])
            if reply.get('dueDate'):story.append(paragraph('Follow-up due: '+reply['dueDate'],styles['Body']))
            append_image_grid(story,list(enumerate(reply.get('images') or [],1)),styles,prefix='Response image')

MARK=re.compile(r'\bthis\s+is\s+a\s+(?:related\s+)?repeat\s+issue\b',re.I)
IMAGE=re.compile(r'\(?\bimages?\s*#?\s*\d+(?:\s*(?:[,/&–—-]|and|to)\s*#?\s*\d+)*\)?',re.I)
ITEM=re.compile(r'^\s*(\d{1,3})[.)]\s+',re.M)
def repeat_issue_groups(entries):
 groups=OrderedDict()
 for issue,e in enumerate(entries,1):
  value=str(e.get('finding') or '');points=list(ITEM.finditer(value))
  for i,point in enumerate(points):
   block=value[point.end():points[i+1].start() if i+1<len(points) else len(value)].strip()
   if not MARK.search(block):continue
   title=IMAGE.sub('',block);title=re.split(r'\.(?=\s|$)',title,maxsplit=1)[0];title=re.sub(r'\s+',' ',title).strip(' .:-()')
   if not title:continue
   dept=e.get('department') or 'Unassigned';key=title.casefold();items=groups.setdefault(dept,OrderedDict())
   record=items.setdefault(key,{'title':title,'refs':[],'count':0})
   record['count']+=1
   ref=(issue,int(point.group(1)))
   if ref not in record['refs']:record['refs'].append(ref)
 return OrderedDict((d,list(items.values())) for d,items in groups.items())

def repeat_table_styles():
    normal,bold='Helvetica','Helvetica-Bold'
    roots=[Path(os.environ.get('AUDIT_FONT_ROOT') or Path(os.environ.get('AUDIT_BRAND_ROOT','/nonexistent/branding')).parent/'fonts'),Path('/Applications/Microsoft Word.app/Contents/Resources/DFonts')]
    for root in roots:
        if (root/'Calibri.ttf').is_file() and (root/'Calibrib.ttf').is_file():
            if 'AuditCalibri' not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont('AuditCalibri',str(root/'Calibri.ttf')));pdfmetrics.registerFont(TTFont('AuditCalibri-Bold',str(root/'Calibrib.ttf')))
            normal,bold='AuditCalibri','AuditCalibri-Bold';break
    body=ParagraphStyle('RepeatBody',fontName=normal,fontSize=11,leading=13.5,textColor=colors.black)
    heading=ParagraphStyle('RepeatBold',parent=body,fontName=bold)
    centre=ParagraphStyle('RepeatCentre',parent=heading,alignment=1)
    return body,heading,centre

def repeat_para(value,style):return Paragraph(html.escape(str(value)).replace('\n','<br/>'),style)

def refs_text(refs):
 by_issue=OrderedDict()
 for issue,point in refs:by_issue.setdefault(issue,[]).append(point)
 if len({p for _,p in refs})==1 and len(by_issue)>1:return 'Issues '+', '.join(map(str,by_issue))+'; Finding '+str(refs[0][1])
 return '\n'.join('Issue '+str(issue)+', Finding'+('s ' if len(points)>1 else ' ')+', '.join(map(str,points)) for issue,points in by_issue.items())
def repeat_issue_pages(groups,company,year,draft,settings,first_page):
 BODY,BOLD,CENTRE=repeat_table_styles()
 normal=BODY.fontName;bold=BOLD.fontName
 STATS={"repeat_findings":sum(item["count"] for items in groups.values() for item in items),"grouped_issues":sum(map(len,groups.values())),"departments":len(groups)}
 para=lambda value,style=BODY:repeat_para(value,style)
 width,height=A4;cw=[76,30,246,width-110-352];header=[para(v,BOLD) for v in ['Department','No.','Issue','Reference']]
 rows=[]
 for department,items in groups.items():
  for n,item in enumerate(items,1):rows.append((department,[para(department,CENTRE),para(n),para(item['title']),para(refs_text(item['refs']))]))
 out=BytesIO();c=canvas.Canvas(out,pagesize=A4);index=0;page=0
 while True:
  furniture(c,width,height,company,year,draft,settings,first_page+page)
  y=height-72
  if page==0:
   c.setFont(bold,14);c.setFillColor(colors.black);c.drawString(55,y,'Repeat Issues from the '+str(int(year)-1)+' Audit');y-=16
   boxes=[]
   for key,label in [('repeat_findings','repeat findings'),('grouped_issues','repeat issues after grouping'),('departments','departments affected')]:
    boxes.append([Paragraph('<font size="19" color="'+('#a52222' if key=='grouped_issues' else '#000000')+'">'+str(STATS[key])+'</font><br/><font name="'+normal+'" size="10">'+label+'</font>',CENTRE)])
   t=Table([[cell for cell in boxes]],colWidths=[(width-110)/3]*3,style=[('GRID',(0,0),(-1,-1),.5,colors.HexColor('#777777')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)])
   _,h=t.wrap(width-110,1000);t.drawOn(c,55,y-h);y-=h+12
   intro=para('The following findings were marked as repeat issues during the '+year+' audit. The reference column shows where each issue is reported in this report.')
   _,h=intro.wrap(width-110,1000);intro.drawOn(c,55,y-h);y-=h+10
  available=y-88;batch=[];heights=[];used=25
  while index+len(batch)<len(rows):
   department,cells=rows[index+len(batch)];rh=max(cell.wrap(w-10,10000)[1] for cell,w in zip(cells,cw))+10
   if used+rh>available:
    if not batch and page>0:raise ValueError('One reference row exceeds a page; cannot split it safely.')
    break
   batch.append((department,cells));heights.append(rh);used+=rh
  if batch:
   data=[header]+[cells for _,cells in batch];styles=[('GRID',(0,0),(-1,-1),.5,colors.HexColor('#777777')),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dce6ef')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]
   start=0
   while start<len(batch):
    end=start
    while end+1<len(batch) and batch[end+1][0]==batch[start][0]:end+=1
    if end>start:styles.append(('SPAN',(0,start+1),(0,end+1)))
    styles.append(('VALIGN',(0,start+1),(0,end+1),'MIDDLE'));start=end+1
   table=Table(data,colWidths=cw,rowHeights=[25]+heights,style=styles);_,h=table.wrap(width-110,10000);table.drawOn(c,55,y-h)
   index+=len(batch)
  elif not rows:
   p=para('No findings contain the required repeat-issue phrases.');_,h=p.wrap(width-110,500);p.drawOn(c,55,y-h)
  c.setFont(normal,8);c.setFillColor(colors.HexColor('#444444'));c.drawString(55,64,'Issue = report issue heading; Finding = numbered point in Observations / Findings.')
  c.showPage();page+=1
  if index>=len(rows):break
 c.save();STATS['repeat_pages']=page;return out.getvalue()

def page_range(start,end):return str(start) if start==end else f'{start} - {end}'

def detailed_contents(sections,cover_count,shift,chart_count,company,year,draft,settings,repeat_count=0):
    buffer=BytesIO();c=canvas.Canvas(buffer,pagesize=A4);width,height=A4;page=cover_count+1;y=height-126;links=[]
    def start(continued=False):
        furniture(c,width,height,company,year,draft,settings,page);c.setFillColor(INK);c.setFont('Helvetica-Bold',19)
        c.drawString(55,height-82,'Detailed Table of Contents'+(' (continued)' if continued else ''))
        if not continued:c.setFont('Helvetica',9);c.drawString(55,height-102,'Departments and audit areas - click a page range to open the section.')
    def next_page():
        nonlocal page,y
        c.showPage();page+=1;y=height-115;start(True)
    start();chart_start=cover_count+shift-chart_count-repeat_count+1
    c.setFont('Helvetica-Bold',10);c.drawString(55,y,'Department risk summary');c.drawRightString(width-55,y,page_range(chart_start,chart_start+chart_count-1));links.append(dict(page=page,rect=[53,y-4,width-53,y+13],target=chart_start));y-=28
    if repeat_count:
        c.setFont('Helvetica-Bold',10);c.drawString(55,y,'Repeat issues');c.drawRightString(width-55,y,page_range(chart_start+chart_count,chart_start+chart_count+repeat_count-1));links.append(dict(page=page,rect=[53,y-4,width-53,y+13],target=chart_start+chart_count));y-=28
    groups=OrderedDict()
    for section in sections:
        key=(section['department'],section['area'])
        groups.setdefault(key,[]).append(section)
    for number,((department,area),items) in enumerate(groups.items(),1):
        if y<90:next_page()
        display_area=re.sub(r'^'+re.escape(department)+r'\s*[-–:]\s*','',area,flags=re.I)
        label=f'{number}. {department}'+(' - '+display_area if display_area and display_area.casefold()!=department.casefold() else '')
        # Keep one line per department/area, reserving the right edge for page ranges.
        font_size=10
        while c.stringWidth(label,'Helvetica',font_size)>width-210 and font_size>6:font_size-=.25
        c.setFont('Helvetica',font_size);c.setFillColor(INK);c.drawString(55,y,label)
        c.setFont('Helvetica',10);c.drawRightString(width-55,y,page_range(items[0]['start']+shift,items[-1]['end']+shift))
        left=55+c.stringWidth(label,'Helvetica',font_size)+7;right=width-115
        if left<right:c.setStrokeColor(colors.HexColor('#9eada0'));c.setDash(1,2);c.line(left,y+1,right,y+1);c.setDash()
        links.append(dict(page=page,rect=[53,y-4,width-53,y+13],target=items[0]['start']+shift));y-=23
    c.save();return buffer.getvalue(),links

def risk_chart_pages(summary,company,year,draft,settings,first_page):
    # Keep all departments together; fit bubble spacing to the available plot width.
    positive=[g for g in summary['departments'] if g['total']]
    chunks=[positive]
    buffer=BytesIO();width,height=landscape(A4);c=canvas.Canvas(buffer,pagesize=(width,height));diagnostics=[]
    for chunk_index,groups in enumerate(chunks):
        furniture(c,width,height,company,year,draft,settings,first_page+chunk_index)
        c.setFillColor(INK);c.setFont('Helvetica-Bold',19);c.drawString(55,height-80,'Overall Audit Findings - By Department')
        risks=summary['risks'];risk_text=' / '.join(f'{risks.get(k,0)} {k}' for k in ['High','Medium','Low']+(['Critical'] if risks.get('Critical') else [])+(['Unrated'] if risks.get('Unrated') else []))
        c.setFont('Helvetica',9);c.drawString(55,height-100,f"{summary['points']} numbered observation points | {len(summary['departments'])} departments | {risk_text}")
        legend_x=61
        for risk in RISK_ORDER:
            if not any(g['highest']==risk for g in positive):continue
            c.setFillColor(colors.HexColor(RISK_COLOURS[risk]));c.circle(legend_x+5,480,5,fill=1,stroke=0);c.setFillColor(INK);c.setFont('Helvetica',8);c.drawString(legend_x+15,477,risk);legend_x+=70
        c.setStrokeColor(colors.HexColor('#7ebac2'));c.rect(55,124,732,333,fill=0,stroke=1);c.setFillColor(colors.HexColor('#aac7f6'));c.rect(55,432,732,25,fill=1,stroke=0)
        c.setFillColor(colors.HexColor('#162e4c'));c.setFont('Helvetica-Bold',11);c.drawString(65,440,'Priority and numbered finding count'+(f' ({chunk_index+1}/{len(chunks)})' if len(chunks)>1 else ''))
        x0,y0,x1,y1=120,166,770,414
        c.setStrokeColor(colors.black);c.setLineWidth(1);c.line(x0,y0,x1,y0);c.line(x0,y0,x0,y1)
        for x,y,angle in [(x1,y0,0),(x0,y1,90)]:
            c.saveState();c.translate(x,y);c.rotate(angle);path=c.beginPath();path.moveTo(0,0);path.lineTo(-6,2.5);path.lineTo(-4,0);path.lineTo(-6,-2.5);path.close();c.setFillColor(colors.black);c.drawPath(path,fill=1,stroke=0);c.restoreState()
        categories=['Low','Medium','High']+(['Critical'] if any(g['highest']=='Critical' for g in groups) else [])+(['Unrated'] if any(g['highest']=='Unrated' for g in groups) else [])
        bucket={k:[g for g in groups if g['highest']==k] for k in categories};radius=21.0
        def minimum_width(k):return max(75,len(bucket[k])*(2*radius+2))
        while sum(minimum_width(k) for k in categories)>x1-x0-14:radius-=.5
        minimums={k:minimum_width(k) for k in categories};extra=(x1-x0-14)-sum(minimums.values());weight=sum(len(v) for v in bucket.values()) or 1;cursor=x0+7;bands={}
        for category in categories:
            band_width=minimums[category]+extra*len(bucket[category])/weight;bands[category]=(cursor,cursor+band_width);cursor+=band_width
        maximum=max([g['total'] for g in groups] or [1]);tick_max=10 if maximum<=10 else int(math.ceil(maximum/10)*10)
        zero=y0+radius+7;step=(y1-radius-7-zero)/tick_max
        c.setFont('Helvetica',8);c.setFillColor(colors.black)
        for n in sorted(set([*range(0,tick_max+1,max(1,tick_max//7 if tick_max>10 else 2)),tick_max])):
            c.drawRightString(x0-6,zero+n*step-2,str(n))
        for category,(left,right) in bands.items():c.drawCentredString((left+right)/2,153,category)
        c.drawCentredString((x0+x1)/2,140,'Highest recorded priority of the department')
        c.saveState();c.translate(83,290);c.rotate(90);c.drawCentredString(0,0,'Numbered observation / finding points');c.restoreState()
        c.setStrokeColor(colors.HexColor('#8c8c8c'));c.setDash(3,3);c.line(x0,zero+tick_max/2*step,x1,zero+tick_max/2*step)
        if 'High' in bands:c.line(bands['High'][0],y0,bands['High'][0],y1)
        c.setDash();positions=[]
        for category,items in bucket.items():
            left,right=bands[category]
            for i,g in enumerate(items):
                cx=left+(i+.5)*(right-left)/len(items);cy=zero+g['total']*step;r=radius
                if not (cx-r-.3>=x0+5 and cx+r+.3<=x1-5 and cy-r-.3>=y0+5 and cy+r+.3<=y1-5):raise ValueError('Bubble extends outside chart bounds')
                positions.append(dict(department=g['department'],x=cx,y=cy,r=r));base=colors.HexColor(RISK_COLOURS[category])
                c.saveState();path=c.beginPath();path.circle(cx,cy,r);c.clipPath(path,stroke=0);c.radialGradient(cx-r*.22,cy+r*.25,r*1.45,[colors.white,base],[0,1],True);c.restoreState();c.setStrokeColor(base);c.setLineWidth(.6);c.circle(cx,cy,r,fill=0,stroke=1)
                lines=textwrap.wrap(g['department'],width=12,max_lines=2,placeholder='...')+[f"{g['total']} findings",f"{g['risks'].get('High',0)} High"]
                c.setFillColor(colors.black);c.setFont('Helvetica-Bold',min(6.8,r*.32))
                for j,line in enumerate(lines):c.drawCentredString(cx,cy+(len(lines)-1)*min(4,r*.19)-j*min(8,r*.38)-2,line)
        for i,a in enumerate(positions):
            for b in positions[i+1:]:
                if math.hypot(a['x']-b['x'],a['y']-b['y'])<a['r']+b['r']+1:raise ValueError('Overlapping risk bubbles')
        if not groups:c.setFillColor(INK);c.setFont('Helvetica',11);c.drawCentredString((x0+x1)/2,290,'No numbered observation points in this report.')
        c.setFillColor(INK);c.setFont('Helvetica',8)
        c.drawString(55,96,f"Counts use numbered points in Observations / Findings, including restarted lists. {summary['unnumbered']} unnumbered observation section(s) excluded.")
        c.drawString(55,81,f"Each point inherits its section's priority. {summary['sections']} saved sections are not counted as {summary['sections']} findings.")
        c.drawString(55,66,'Colour and horizontal band show the highest priority; each bubble also states the number of High-priority points.')
        diagnostics.extend(positions);c.showPage()
    c.save();return buffer.getvalue(),diagnostics

def audit_area_sort_key(entry):
    def natural(value):return tuple((1,int(part)) if part.isdigit() else (0,part.casefold()) for part in re.split(r'(\d+)',value))
    area=str(entry.get('area') or '').strip()
    return (natural(str(entry.get('department') or 'Unassigned')),not bool(area),natural(area),entry.get('capturedAt') or '',entry.get('id') or '')

def build(payload):
    draft=payload.get('draftReport') is True
    entries=[e for e in payload.get('entries',[]) if (e.get('status')=='Draft')==draft]
    if not entries:raise ValueError('No findings in the selected report mode.')
    year=annual_year(payload,entries);settings=payload.get('reportSettings') or {};company=str(payload.get('auditEntity') or settings.get('auditClientName') or 'Audit')
    if any(e.get('entity') and e['entity']!=company for e in entries):raise ValueError('Export one company at a time.')
    source_integrity(payload,entries)
    entries=sorted(entries,key=audit_area_sort_key)
    summary=report_summary(entries)
    styles=getSampleStyleSheet();styles.add(ParagraphStyle(name='Body',fontName='Helvetica',fontSize=10,leading=14,spaceAfter=9,textColor=INK));styles.add(ParagraphStyle(name='Caption',fontName='Helvetica',fontSize=9,leading=12,spaceAfter=8,textColor=INK,alignment=1));styles.add(ParagraphStyle(name='Small',fontName='Helvetica',fontSize=8,leading=10,spaceAfter=5,textColor=INK))
    story=[Spacer(1,1)]
    previous=None
    for index,e in enumerate(entries,1):
        story.append(PageBreak());department=e.get('department') or 'Unassigned'
        area=str(e.get('area') or '').strip();group=(department,area)
        if group!=previous:
            display_area=re.sub(r'^'+re.escape(department)+r'\s*[-–:]\s*','',area,flags=re.I)
            title=department+(' - '+display_area if display_area and display_area.casefold()!=department.casefold() else '')
            story.append(paragraph(title,styles['Title']));previous=group
        heading=paragraph(('Draft issue ' if draft else 'Issue ')+str(index)+' | Priority: '+str(e.get('priority') or 'Unrated'),styles['Heading2']);heading.section_info=dict(id=str(e.get('id') or index),department=department,area=str(e.get('area') or '').strip(),title=section_title(e),index=index);story.append(heading)
        story.extend([paragraph('Company: '+company,styles['Body']),paragraph('Audit area: '+(area or 'Not specified'),styles['Body'])]);append_finding(story,e,styles)
    class AnnualDocument(SimpleDocTemplate):
        def afterFlowable(self,flowable):
            if hasattr(flowable,'section_info'):self.sections.append({**flowable.section_info,'start':self.page})
    body=BytesIO();doc=AnnualDocument(body,pagesize=A4,leftMargin=55,rightMargin=55,topMargin=55,bottomMargin=55);doc.sections=[]
    def footer(c,document):
        if document.page==1:report_cover(c,company,year,draft,settings)
        else:furniture(c,A4[0],A4[1],company,year,draft,settings)
    doc.build(story,onFirstPage=footer,onLaterPages=footer);body_reader=PdfReader(BytesIO(body.getvalue()));sections=doc.sections;cover_count=sections[0]['start']-1
    for i,section in enumerate(sections):section['end']=sections[i+1]['start']-1 if i+1<len(sections) else len(body_reader.pages)
    chart_count=1;toc_count=1;repeat_groups=repeat_issue_groups(entries)
    repeat_count=len(PdfReader(BytesIO(repeat_issue_pages(repeat_groups,company,year,draft,settings,1))).pages)
    for _ in range(8):
        shift=toc_count+chart_count+repeat_count;toc,links=detailed_contents(sections,cover_count,shift,chart_count,company,year,draft,settings,repeat_count);new_count=len(PdfReader(BytesIO(toc)).pages)
        if new_count==toc_count:break
        toc_count=new_count
    else:raise ValueError('Contents pagination did not converge')
    charts,diagnostics=risk_chart_pages(summary,company,year,draft,settings,cover_count+toc_count+1)
    repeats=repeat_issue_pages(repeat_groups,company,year,draft,settings,cover_count+toc_count+chart_count+1)
    writer=PdfWriter()
    def add_body(page):
        writer.add_page(page);number=BytesIO();c=canvas.Canvas(number,pagesize=A4);c.setFillColor(colors.HexColor('#b7433d') if draft else INK);c.setFont('Helvetica-Bold',9);c.drawRightString(A4[0]-55,25,str(len(writer.pages)));c.save();writer.pages[-1].merge_page(PdfReader(BytesIO(number.getvalue())).pages[0])
    for page in body_reader.pages[:cover_count]:writer.add_page(page)
    writer.append(PdfReader(BytesIO(toc)),import_outline=False);writer.append(PdfReader(BytesIO(charts)),import_outline=False);writer.append(PdfReader(BytesIO(repeats)),import_outline=False)
    for page in body_reader.pages[cover_count:]:add_body(page)
    for link in links:writer.add_annotation(link['page']-1,Link(rect=link['rect'],target_page_index=link['target']-1,fit=Fit.fit()))
    parents={}
    for section in sections:
        department=section['department'];target=section['start']+shift-1
        if department not in parents:parents[department]=writer.add_outline_item(department,target)
        writer.add_outline_item(section['title'],target,parent=parents[department])
    writer.add_outline_item('Department risk summary',cover_count+toc_count)
    writer.add_outline_item('Repeat issues',cover_count+toc_count+chart_count)
    writer.add_metadata({'/Title':f"{company} - {year} {'Draft' if draft else 'Finalised'} Audit Report",'/Subject':'Numbered observation points; detailed contents; department risk summary','/AuditReportYear':year,'/AuditReportMode':'draft' if draft else 'final','/AuditNumberedPoints':str(summary['points']),'/AuditSections':str(len(sections)),'/AuditChartPages':str(chart_count)})
    result=BytesIO();writer.write(result);return result.getvalue()

if __name__=='__main__':sys.stdout.buffer.write(build(json.loads(sys.stdin.read())))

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

REPEAT_PATTERN=re.compile(r'\brepeat\s+issues?\b',re.I)

def repeat_issue_groups(entries):
    groups=OrderedDict()
    for entry in entries:
        lines=str(entry.get('finding') or '').splitlines();blocks=[];current=[]
        for line in lines:
            if POINT_PATTERN.match(line):
                if current:blocks.append('\n'.join(current))
                current=[line]
            else:current.append(line)
        if current:blocks.append('\n'.join(current))
        for block in blocks:
            if not REPEAT_PATTERN.search(block):continue
            # This text-only summary omits image references; original findings stay intact.
            cleaned=re.sub(r'\(?\bimages?\s*#?\s*\d+(?:\s*(?:[,/&–—-]|and|to)\s*#?\s*\d+)*\)?','',block,flags=re.I)
            cleaned=POINT_PATTERN.sub('',cleaned,count=1).strip()
            cleaned=re.sub(r'[ \t]+([.,;:])',r'\1',cleaned)
            if cleaned:groups.setdefault(entry.get('department') or 'Unassigned',[]).append(cleaned)
    return groups

# Consolidation uses only observation blocks explicitly marked as repeat issues.
# Department-specific topics avoid merging unrelated risks just because words overlap.
REPEAT_TOPICS={
 'plantation':[
 ('mesh_tight',r'wire mesh.{0,100}(?:too tight|tightly|tightened)|(?:too tight|tightly).{0,40}wire mesh','Wire mesh is fitted too tightly and is not being loosened as the palms grow.'),
 ('mesh_secure',r'wire mesh.{0,110}(?:not fixed|not fitted|not.*maintain|poorly|loose|open|torn|fallen|missing|not anchored|not firmly|not secured)','Wire mesh is not properly secured or maintained, with loose, open, damaged or unanchored mesh observed.'),
 ('circle_weeding',r'(?:weeds|creepers|cover crop).{0,90}(?:palm circles|inside the wire mesh)|(?:palm circles|inside the wire mesh).{0,90}(?:weeds|creepers)','Circle weeding is not being carried out to the required standard, with weeds and creepers remaining in the palm circles or inside wire mesh.'),
 ('vop',r'volunteer oil palms?|\bvops?\b','Volunteer oil palms are not being removed during upkeep rounds.'),
 ('upkeep',r'weeds.{0,40}(?:overgrown|seeding)|(?:weeds|creepers|grasses).{0,70}(?:over the palms|covered|overgrown)|(?:palm|palms).{0,35}covered by creepers','Upkeep has not kept pace with growth, leaving overgrown weeds and creepers around palms and harvesting areas.'),
 ('elephant',r'elephant grass','Elephant grass is being slashed instead of uprooted, allowing it to regrow.'),
 ('woody',r'woody weeds?|(?:tree|trees).{0,50}(?:growing|left|not removed)','Woody weeds and trees are being left among the palms instead of being removed during upkeep rounds.'),
 ('beetle',r'(?:rhinoceros|beetle).{0,50}(?:attack|damage|activity)','Beetle damage persists on young palms.'),
 ('dead_palm',r'dead palm.{0,50}(?:left|not removed)|palm.{0,40}dead.{0,30}left','Dead palms are being left in the field rather than removed.'),
 ('efb',r'efb.{0,50}(?:not spread|uneven|heaps)','EFB is being deposited unevenly rather than spread in a single even layer around the palms.'),
 ('fertiliser_weeds',r'fertilis(?:er|ation).{0,65}(?:weedy|before.*weed)|(?:borate|fertiliser).{0,50}applied on weedy','Fertiliser rounds are proceeding before palm circles have been weeded.'),
 ('fertiliser_base',r'fertiliser.{0,50}(?:heap|base|against)|(?:heap|heaped).{0,35}(?:fertiliser|palm)','Fertiliser is being heaped against the palm base instead of spread evenly within the palm circle.'),
 ('harvest',r'(?:bunch|bunches).{0,60}(?:not harvested|left|ground|late|overripe|rott)|ripe bunches not harvested','Bunches are being left uncollected or harvested late, including bunches left on the ground.'),
 ('fronds',r'fronds.{0,55}(?:left|palm circles|not stacked)','Pruned fronds are being left in the palm circles rather than stacked in the interrow.'),
 ('rodent',r'rodent.{0,40}(?:damage|ffb)|bunch.{0,30}chewed','Rodent damage to FFB persists.')],
 'hra':[
 ('id_match',r'id (?:card )?numbers?.{0,85}(?:not match|do not match|does not match|different workers|shared|gang)|(?:shared|same).{0,30}(?:id|staff) number','ID card numbers and gangs are not being reconciled with the control forms, with discrepancies in the records checked.'),
 ('id_condition',r'(?:id card|photo|issue date|id number).{0,65}(?:altered|overwritten|faded|loose|poor condition|missing|covering|damaged|blank|expired)','ID cards in circulation are damaged, altered or incomplete, including problems with photos, identification details or issue dates.'),
 ('absence',r'absenteeism','Absenteeism remains high at muster.'),
 ('storage',r'(?:no space|lack of (?:storage )?space|insufficient|kept outside|being kept outside|packed to the brim|space to walk)','Storage capacity remains inadequate, affecting access to stock or requiring stock to be kept outside.'),
 ('fertiliser_condition',r'(?:fertiliser|fertilizer|npk).{0,45}(?:spillage|spilled|hardened)|(?:spillage|hardened).{0,40}(?:fertiliser|fertilizer|npk)','Fertiliser spillage or hardened fertiliser has not been cleared from storage areas.'),
 ('returned_stock',r'returned.{0,75}(?:not recorded|not.*bin card)|returned stock','Returned stock is not being recorded in the Bin Card, leaving stock records incomplete.'),
 ('expired',r'(?:stock|chemical|bottles|24damide).{0,45}expired|expired.{0,40}(?:stock|chemical|bottles)','Expired stock remains in storage and has not been disposed of.')],
 'accounts':[
 ('stock',r'(?:hts|bin card).{0,60}(?:differ|physical|balance)|physical.{0,50}(?:hts|bin card)','Stock balances in HTS and the Bin Card do not reconcile with physical counts.'),
 ('voucher_number',r'vouchers?.{0,80}(?:not numbered|running sequence|not.*sequence)','Bank payment vouchers are not being numbered in a running sequence.'),
 ('voucher_docs',r'(?:without a payment voucher|not been signed|not signed|supporting documents only|incomplete.*attachment)','Payment documentation remains incomplete, including missing payment vouchers or approval signatures.'),
 ('balances',r'vendor variance|suppliers loan|no details in the ledger','Balance sheet balances are not supported by a breakdown or adequate ledger documentation.')],
 'fleet':[
 ('logbook',r'logbook.{0,70}(?:incomplete|not standard|differ|error|late|not.*check)|usage records','Vehicle logbooks are not consistently completed, standardised or checked.'),
 ('lamps',r'faulty lamps?|(?:lamps?|indicators?).{0,35}not working','Faulty vehicle lamps have not been repaired.'),
 ('filter',r'air filters?.{0,40}(?:dusty|dirty|not clean)|dusty.{0,30}air filters?','Air filters are not being cleaned regularly.')],
 'heavy':[
 ('engine',r'(?:dusty|dirty).{0,30}engines?|engines?.{0,40}(?:dusty|dirty)','Engines are not being cleaned regularly, leaving dust and dirt on the machines checked.'),
 ('parts',r'(?:awaiting|pending).{0,40}(?:approval|parts)|approval.{0,35}parts','Approval or supply of replacement parts for worn components remains outstanding.'),
 ('servicing',r'(?:passed their next service|overdue servic|servic.{0,25}overdue|no last or next service)','Servicing is overdue or the preventive maintenance schedule is incomplete.'),
 ('logbooks',r'logbook.{0,80}(?:differ|wrong|not standard|incorrect)|daily hour.{0,30}(?:wrong|incorrect)','Logbook formats are not standardised and daily operating hours are not consistently recorded correctly.')],
 'security':[
 ('housekeeping',r'dirty surroundings|rubbish|scrap wood','Housekeeping at security posts is poor, with rubbish and discarded materials left around the posts.'),
 ('handover',r'handover.{0,60}(?:poor|incomplete|no|missing|not)|poor shift handover|no log book|no handover book','Shift handover records are missing or incomplete.'),
 ('uniform',r'not in uniform|neither.*vest|not.*prescribed uniform','Guards on duty are not consistently wearing the prescribed uniform.'),
 ('register',r'(?:gate vehicle register|vehicle register).{0,50}(?:incomplete|not|poor)','The gate vehicle register is not properly maintained, with incomplete movement or load details.')],
 'nursery': [('soil',r'soil.{0,30}not sieved|soil is not being sieved','Soil is not being sieved before bag filling, leaving unsuitable material in the polybags.')],
 'hse':[('sickbay',r'(?:sick bay|clinical bed|medical equipment|bed and chair)','The sick bay is not adequately equipped, including the required clinical bed or chair.')],
 'it':[('internet',r'internet|connectivity|connection.{0,30}(?:unstable|disconnect)','Internet connectivity remains unreliable in the locations checked.')],
 'roads':[
 ('ruts',r'deep ruts','Deep ruts remain on road sections and junctions.'),
 ('drainage',r'no working side drains|no side drains|water collecting|water was.*collect','Road drainage is inadequate, allowing water to collect on the road.'),
 ('bridge',r'broken bridge|bridge.{0,40}(?:broken|repair|damaged)','Damaged bridge crossings remain under repair or require attention.')]
}

def consolidate_repeat_issues(groups):
    result=OrderedDict()
    for department,issues in groups.items():
        key=department.casefold();category=next((name for name in REPEAT_TOPICS if (re.search(r"\bit\b",key) if name=="it" else name in key)),None)
        summaries=OrderedDict()
        for issue in issues:
            # Exclude prior-year explanations and management promises from current evidence.
            current=re.split(r'\b(?:this|these)\s+(?:is|are)\s+(?:a\s+)?(?:related\s+)?repeat\s+issues?\b',issue,maxsplit=1,flags=re.I)[0]
            flat=re.sub(r'\s+',' ',current).casefold();matched=False
            for topic,pattern,summary in REPEAT_TOPICS.get(category,[]):
                if re.search(pattern,flat):summaries.setdefault(topic,summary);matched=True
            if not matched:
                title=current.split('\n')[0].strip(' .:-') or issue.split('\n')[0].strip()
                title=REPEAT_PATTERN.sub('',title).strip(' .:()-')
                normal=re.sub(r'[^a-z0-9]+',' ',title.casefold()).strip()
                # Unknown topics are retained; only exact normalised headings consolidate.
                if title:summaries.setdefault('other:'+normal,title.rstrip('.')+'.')
        if 'beetle' in summaries and 'dead_palm' in summaries:
            summaries['beetle']+=' Dead palms are also being left in the field rather than removed.';summaries.pop('dead_palm')
        order=[topic for topic,_,_ in REPEAT_TOPICS.get(category,[])]
        if category=='plantation':order=['mesh_secure','mesh_tight','circle_weeding','vop','upkeep','elephant','woody','beetle','dead_palm','efb','fertiliser_weeds','fertiliser_base','harvest','fronds','rodent']
        if summaries:result[department]=[summaries[k] for k in sorted(summaries,key=lambda k:order.index(k) if k in order else len(order))]
    department_order=['plantation','nursery','hra','security','hse','accounts','fleet','heavy','it']
    def department_rank(name):
        return next((i for i,key in enumerate(department_order) if (re.search(r"\bit\b",name.casefold()) if key=="it" else key in name.casefold())),len(department_order))
    return OrderedDict(sorted(result.items(),key=lambda item:department_rank(item[0])))

def repeat_issue_pages(groups,company,year,draft,settings,first_page):
    out=BytesIO();styles=getSampleStyleSheet()
    body=ParagraphStyle(name='RepeatBody',fontName='Helvetica',fontSize=10,leading=13,spaceAfter=7,textColor=colors.black)
    label=ParagraphStyle(name='RepeatLabel',parent=body,spaceAfter=0)
    heading=ParagraphStyle(name='RepeatHeading',fontName='Helvetica-Bold',fontSize=12,leading=16,spaceAfter=10,textColor=colors.black)
    story=[paragraph('Repeat Issues by Department:',heading)]
    if not groups:story.append(paragraph('No observation items marked “repeat issue” were found in this report.',body))
    else:
        rows=[[paragraph('Department',label),paragraph('Issues',label)]]
        lines=[]
        for department,issues in groups.items():
            lines.append(('LINEABOVE',(0,len(rows)),(-1,len(rows)),.5,colors.black))
            for i,issue in enumerate(issues,1):rows.append([paragraph(department,label) if i==1 else '',paragraph(f'{i}. '+issue,body)])
        story.append(Table(rows,colWidths=[100,A4[0]-210],repeatRows=1,splitInRow=1,style=[('VALIGN',(0,0),(-1,-1),'TOP'),('BOX',(0,0),(-1,-1),.5,colors.black),('LINEBEFORE',(1,0),(1,-1),.5,colors.black),('LINEBELOW',(0,0),(-1,0),.5,colors.black),*lines,('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]))
    def footer(c,doc):furniture(c,A4[0],A4[1],company,year,draft,settings,first_page+doc.page-1)
    SimpleDocTemplate(out,pagesize=A4,leftMargin=55,rightMargin=55,topMargin=65,bottomMargin=58).build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()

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
        heading=paragraph(('Draft finding ' if draft else 'Finding ')+str(index)+' | Priority: '+str(e.get('priority') or 'Unrated'),styles['Heading2']);heading.section_info=dict(id=str(e.get('id') or index),department=department,area=str(e.get('area') or '').strip(),title=section_title(e),index=index);story.append(heading)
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
    chart_count=1;toc_count=1;repeat_groups=consolidate_repeat_issues(repeat_issue_groups(entries))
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

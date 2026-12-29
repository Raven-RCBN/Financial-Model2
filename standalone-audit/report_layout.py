"""Annual report layout shared by draft/final exports for all companies and years."""
import os,re,json,html,unicodedata
from pathlib import Path
from collections import OrderedDict,Counter
from io import BytesIO
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,PageBreak,Table,Flowable
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from pypdf import PdfReader,PdfWriter
from pypdf.annotations import Link
from pypdf.generic import Fit
ROOT=Path(__file__).resolve().parent
old=None
DRAFT=True

def configure_fonts():
 roots=[Path(os.environ.get('AUDIT_FONT_ROOT') or Path(os.environ.get('AUDIT_BRAND_ROOT','/nonexistent/branding')).parent/'fonts'),ROOT/'fonts']
 # Developer runtime fonts are optional; deployed fonts live outside the code release.
 roots.append(Path('/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/Resources/fonts/truetype'))
 for name,file,fallback in [('Mock','Carlito-Regular.ttf','Helvetica'),('Mock-Bold','Carlito-Bold.ttf','Helvetica-Bold')]:
  font=next((root/file for root in roots if (root/file).exists()),None)
  if font:pdfmetrics.registerFont(TTFont(name,str(font)))
  else:pdfmetrics.registerFont(pdfmetrics.Font(name,fallback,'WinAnsiEncoding'))
configure_fonts()
W,H=A4;LEFT=42;RIGHT=W-42;WIDTH=W-84;GREEN=colors.HexColor('#193e2c');GOLD=colors.HexColor('#d6b548');MUTED=colors.HexColor('#64716a');LINE=colors.HexColor('#aab8ae')
S={
 'body':ParagraphStyle('Body',fontName='Mock',fontSize=11,leading=13.5,spaceAfter=4),
 'label':ParagraphStyle('Label',fontName='Mock-Bold',fontSize=11,leading=13.5,textColor=GREEN),
 'small':ParagraphStyle('Small',fontName='Mock',fontSize=9,leading=11,textColor=MUTED),
 'caption':ParagraphStyle('Caption',fontName='Mock',fontSize=9,leading=11,alignment=1,spaceAfter=2),
 'table':ParagraphStyle('Table',fontName='Mock',fontSize=10,leading=12),
 'tablebold':ParagraphStyle('TableBold',fontName='Mock-Bold',fontSize=10,leading=12),
 'title':ParagraphStyle('Title',fontName='Mock-Bold',fontSize=22,leading=25,textColor=GREEN,spaceAfter=8),
}
MARK=re.compile(r'\bthis\s+is\s+a\s+(?:related\s+)?repeat\s+issue\b',re.I)
POINT=re.compile(r'^\s*(\d{1,3})[.)]\s+',re.M)
IMAGE=re.compile(r'\(?\bimages?\s*#?\s*\d+(?:\s*(?:[,/&–—-]|and|to)\s*#?\s*\d+)*\)?',re.I)
PRIORITY={'Critical':0,'High':1,'Medium':2,'Low':3}
COL={'Critical':'#9b182b','High':'#c42125','Medium':'#e9ba18','Low':'#b8dfe9','Good point':'#2d802e','Unrated':'#e0e5e1'}
PHOTOS=[]
def esc(x):return html.escape(str('' if x is None else x)).replace('\n','<br/>')
def p(x,style='body'):return Paragraph(esc(x),S[style])
def norm(x):return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',str(x))).casefold()
def furniture(c,company,year,section='',number=None):
 c.saveState();logo=old.get_logo()
 if logo:c.drawImage(str(logo),LEFT,H-47,18,23,preserveAspectRatio=True,mask='auto')
 c.setFillColor(MUTED);c.setFont('Mock',9);client=company+', Internal Audit Report '+year
 while c.stringWidth(client,'Mock',9)>WIDTH-160:client=client[:-2]
 c.drawString(LEFT+26,H-37,client);c.drawRightString(RIGHT,H-37,section)
 c.setStrokeColor(GREEN);c.setLineWidth(.5);c.line(LEFT,H-52,RIGHT,H-52);c.setStrokeColor(LINE);c.line(LEFT,39,RIGHT,39)
 c.setFont('Mock',9);c.drawString(LEFT,25,'Private & Confidential');c.drawCentredString(W/2,25,'DRAFT - FOR REVIEW ONLY' if DRAFT else year+' FINALISED AUDIT REPORT')
 if number is not None:c.setFillColor(GREEN);c.drawRightString(RIGHT,25,str(number))
 c.restoreState()
def text_range(parts):
 values=sorted(set(parts));out=[];i=0
 while i<len(values):
  j=i
  while j+1<len(values) and values[j+1]==values[j]+1:j+=1
  out.append(str(values[i]) if i==j else str(values[i])+'–'+str(values[j]));i=j+1
 return ', '.join(out)
def map_entry(e,index):
 original=str(e.get('finding') or '');matches=list(POINT.finditer(original));multi=len(matches)>1
 explicit_title=str(e.get('findingTitle') or '').strip();body=original;title=explicit_title
 if not title:
  if multi:title=(str(e.get('area') or 'Saved finding'))+' — multiple observations'
  else:
   text=POINT.sub('',original,count=1).strip();first_line=text.splitlines()[0] if text else ''
   if '\n' in text and not re.search(r'\.(?=\s|$)',first_line):title=IMAGE.sub('',first_line).strip(' .:-');body=text[len(first_line):].strip()
   else:
    first=re.split(r'\.(?=\s|$)',text,maxsplit=1);title=IMAGE.sub('',first[0]).strip(' .:-');body=first[1].strip() if len(first)>1 else text
  title=title or 'Observation'
 good=e.get('findingType')=='Good point';repeat=e.get('repeatIssue') is True if 'repeatIssue' in e else bool(MARK.search(original))
 previous=str(e.get('previousYearFinding') or '').strip()
 if not previous and repeat and not good and not multi:
  match=MARK.search(body)
  if match:previous=body[match.start():].strip();body=body[:match.start()].strip()
 if not body:body=POINT.sub('',original,count=1).strip() or 'Not recorded.'
 # Prove moving title/previous-year text did not discard observation wording.
 expected=norm(IMAGE.sub('',POINT.sub('',original,count=1) if not multi else original))
 represented=norm(IMAGE.sub('',title+' '+body+' '+previous))
 if expected not in represented:
  body=original;previous=str(e.get('previousYearFinding') or '').strip() # preserve legacy text intact if parsing is ambiguous
 return {'entry':e,'id':str(e.get('id') or index),'dept':e.get('department') or 'Unassigned','area':str(e.get('area') or 'Not specified'),'title':title,'body':body,'previous':previous if repeat and not good else '','good':good,'repeat':repeat and not good,'priority':e.get('priority') if e.get('priority') in PRIORITY else 'Unrated','multi':multi,'unclassified':'findingType' not in e}
class AreaHeader(Flowable):
 def __init__(self,key,records):super().__init__();self.key=key;self.records=records;self.height=63;self.width=WIDTH;self.keepWithNext=True
 def draw(self):
  c=self.canv;dept,area=self.key;c.setFillColor(GREEN);c.setFont('Mock-Bold',22);label=dept+(', '+area if area.casefold()!=dept.casefold() else '');font=22
  while c.stringWidth(label,'Mock-Bold',font)>WIDTH:font-=.5
  c.setFont('Mock-Bold',font);c.drawString(0,42,label);c.setFillColor(GOLD);c.rect(0,29,30,2,fill=1,stroke=0)
  cnt=Counter('Good point' if x['good'] else x['priority'] for x in self.records);detail=', '.join(str(cnt[k])+' '+k for k in ['Critical','High','Medium','Low','Unrated','Good point'] if cnt[k])
  c.setFillColor(MUTED);c.setFont('Mock',10);c.drawString(0,13,str(len(self.records))+' findings: '+detail+'. Highest rating first.')
class FindingHeader(Flowable):
 def __init__(self,record,n):
  super().__init__();self.record=record;self.n=n;self.width=WIDTH;self.keepWithNext=True
  title=(str(n)+'. ' if not record['good'] else '')+record['title'];self.para=p(title,'label');_,h=self.para.wrap(WIDTH-185,10000);self.height=max(30,h+12)
 def draw(self):
  c=self.canv;c.setStrokeColor(GREEN);c.setLineWidth(.8);c.line(0,self.height-1,WIDTH,self.height-1);self.para.drawOn(c,0,self.height-7-self.para.height)
  rec=self.record;rating='Good point' if rec['good'] else rec['priority'];c.setFillColor(colors.HexColor(COL[rating]));c.rect(WIDTH-84,self.height-22,84,17,fill=1,stroke=0);c.setFillColor(colors.white if rating in ['High','Critical','Good point'] else GREEN);c.setFont('Mock-Bold',9);c.drawCentredString(WIDTH-42,self.height-17,rating if rec['good'] else rating+' priority')
  if not rec['good']:
   c.setFont('Mock',9);c.setFillColor(MUTED);c.drawRightString(WIDTH-93,self.height-17,'Repeat from '+str(int(YEAR)-1) if rec['repeat'] else 'New this year')
def field(label,value):
 if not str(value or '').strip():return None
 return Table([[p(label,'label'),p(value)]],colWidths=[89,WIDTH-89],splitInRow=1,style=[('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),4),('TOPPADDING',(0,0),(-1,-1),2),('BOTTOMPADDING',(0,0),(-1,-1),4)])
def add_field(story,label,value):
 t=field(label,value)
 if t:story.append(t)
def add_photos(story,images,prefix='Image'):
 cells=[];tails=[];column=WIDTH/2
 for i,image in enumerate(images,1):
  img=old.evidence_image(image,compact=True)
  if not img:raise ValueError('Unsupported or missing evidence')
  PHOTOS.append(image.get('dataUrl') or image.get('url'))
  scale=min(1,(column-16)/img.drawWidth,150/img.drawHeight);img.drawWidth*=scale;img.drawHeight*=scale
  desc=str(image.get('description') or '').strip();caption=desc if re.match(r'^'+prefix+r'\s*\d+',desc,re.I) else prefix+' '+str(i)+'.'+(' '+desc if desc else '')
  cap=p(caption,'caption')
  if cap.wrap(column-12,10000)[1]>290:
   parts=cap.split(column-12,290);cap=parts[0];tails.extend(parts[1:])
  cells.append([img,cap])
 for i in range(0,len(cells),2):
  row=cells[i:i+2];story.append(Table([row],colWidths=[column]*len(row),hAlign='CENTER',style=[('ALIGN',(0,0),(-1,-1),'CENTER'),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
 story.extend(tails)
def actions_story(story,rec):
 e=rec['entry'];actions=e.get('actions') or [];src=e.get('sourceReport') or {}
 if src.get('originalRecommendation'):add_field(story,'Original recommendation',src['originalRecommendation'])
 if src:
  add_field(story,'Original management response',src.get('managementResponse') or 'Not recorded.')
  add_field(story,'Original timeline',src.get('timeline') or 'Not recorded.')
  for table in src.get('tables') or []:
   rows=table.get('rows') or []
   if rows:
    count=max(len(row) for row in rows);data=[[p(cell,'small') for cell in row]+['']*(count-len(row)) for row in rows]
    story.append(Table(data,colWidths=[WIDTH/count]*count,repeatRows=1,splitInRow=1,style=[('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.3,LINE)]))
 if not actions and not src.get('originalRecommendation'):add_field(story,'Recommendation',e.get('recommendation') or 'Not recorded.')
 for i,a in enumerate(actions,1):
  add_field(story,'Recommendation'+(' '+str(i) if len(actions)>1 else ''),a.get('description') or 'Not recorded.')
  if not rec['good'] or a.get('owner') or a.get('dueDate') or a.get('responses'):
   strip='Action   Person: '+str(a.get('owner') or 'Not assigned')+'     Email: '+str(a.get('email') or 'Not assigned')+'     Due: '+str(a.get('dueDate') or 'Not set')+'     Status: '+str(a.get('status') or 'Open')
   story.append(Table([[p(strip,'small')]],colWidths=[WIDTH],style=[('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#eef2ef')),('LEFTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]))
  for event in a.get('reopenHistory') or []:add_field(story,'History',json.dumps(event,ensure_ascii=False))
  for response in a.get('responses') or []:
   add_field(story,'Response',str(response.get('author') or '')+' | '+str(response.get('createdAt') or '')+' | Status: '+str(response.get('status') or '')+' | Follow-up due: '+str(response.get('dueDate') or 'Not set')+'\n'+str(response.get('text') or ''));add_photos(story,response.get('images') or [],'Response image')
 story.append(Spacer(1,7))
class BodyDocument(SimpleDocTemplate):
 def afterFlowable(self,f):
  if not isinstance(f,(AreaHeader,FindingHeader,Table,Paragraph)):return
  if isinstance(f,AreaHeader):self.current_area=f.key;self.active=None;self.areas.setdefault(f.key,[]).append(self.page);self.started_area=True
  if isinstance(f,FindingHeader):self.active=f.record['id'];self.titles[self.active]=f.record['title'];self.starts[self.active]=self.page
  if self.first_flowable is None:self.first_flowable=f;self.continuation=self.page_active if self.page_active and not isinstance(f,(AreaHeader,FindingHeader)) else None
  if self.active:self.pages_by_id.setdefault(self.active,set()).add(self.page)
  if self.current_area:self.areas.setdefault(self.current_area,[]).append(self.page)
 def beforePage(self):self.first_flowable=None;self.page_active=self.active;self.continuation=None;self.started_area=False
 def afterPage(self):self.page_end(self.canv,self)

def body_pdf(records,company,year):
 story=[];groups=OrderedDict()
 for rec in records:groups.setdefault((rec['dept'],rec['area']),[]).append(rec)
 for gi,(key,recs) in enumerate(groups.items()):
  if gi:story.append(PageBreak())
  story.append(AreaHeader(key,recs));n=0
  for rec in recs:
   if not rec['good']:n+=1
   story.append(FindingHeader(rec,n));add_field(story,'Finding',rec['body']);add_field(story,'Last year',rec['previous'])
   images=rec['entry'].get('observationImages') or ([{'url':rec['entry'].get('photoUrl'),'dataUrl':rec['entry'].get('photoDataUrl'),'description':rec['entry'].get('photoName')}] if rec['entry'].get('photoUrl') or rec['entry'].get('photoDataUrl') else [])
   add_photos(story,images);add_field(story,'Impact',rec['entry'].get('impact') or 'Not recorded.');actions_story(story,rec)
 out=BytesIO();doc=BodyDocument(out,pagesize=A4,leftMargin=LEFT,rightMargin=LEFT,topMargin=88,bottomMargin=54);doc.active=None;doc.current_area=None;doc.pages_by_id={};doc.starts={};doc.areas={};doc.titles={}
 def onend(c,d):
  furniture(c,company,year,', '.join(d.current_area or ()))
  if d.continuation:
   c.setFont('Mock-Bold',10);c.setFillColor(GREEN);title=d.titles[d.continuation]+', continued';maxw=WIDTH
   while c.stringWidth(title,'Mock-Bold',10)>maxw:title=title[:-15]+'… continued'
   c.drawString(LEFT,H-75,title)
 # Draw continuation furniture after flowables have established the page context.
 doc.page_end=onend;doc.build(story)
 return out.getvalue(),doc,groups

def draw_para(c,text,x,y,width,style='body'):
 q=p(text,style);_,h=q.wrap(width,10000);q.drawOn(c,x,y-h);return h

def table_pages(rows,company,year,section,first_page,colwidths,title,intro='',summary_stats=None):
 out=BytesIO();c=canvas.Canvas(out,pagesize=A4);remaining=list(rows[1:]);page=0;links=[]
 while True:
  furniture(c,company,year,section,first_page+page);y=H-78
  if page==0:
   y-=draw_para(c,title,LEFT,y,WIDTH,'title')+7
   if summary_stats:
    c.setFillColor(GOLD);c.rect(LEFT,y+1,30,2,fill=1,stroke=0)
    y-=draw_para(c,intro,LEFT,y-10,WIDTH,'small')+24;intro=''
    boxw=WIDTH/len(summary_stats)
    for i,(number,label) in enumerate(summary_stats):
     c.setFont('Mock-Bold',24);c.setFillColor(GREEN);c.drawString(LEFT+i*boxw,y-25,str(number));c.setFont('Mock',10);c.setFillColor(MUTED);c.drawString(LEFT+i*boxw,y-43,label)
    y-=62
   if intro:y-=draw_para(c,intro,LEFT,y,WIDTH,'small')+10
  if section=='Summary':y-=draw_para(c,'Results by department',LEFT,y,WIDTH,'label')+8
  batch=[];heights=[];used=23;available=y-75
  while remaining:
   row=remaining[0];h=max(p(cell,'tablebold' if j==2 and section=='Repeat issues' else 'table').wrap(w-8,10000)[1] for j,(cell,w) in enumerate(zip(row,colwidths)))+8
   if used+h>available:
    if not batch and page>0:raise ValueError('Table row exceeds available page height')
    break
   batch.append(remaining.pop(0));heights.append(h);used+=h
  if batch:
   data=[[Paragraph(esc(v),ParagraphStyle('WhiteHeader',parent=S['tablebold'],textColor=colors.white)) for v in rows[0]]]+[[p(v,'tablebold' if i==2 and section=='Repeat issues' else 'table') for i,v in enumerate(row)] for row in batch]
   t=Table(data,colWidths=colwidths,rowHeights=[23]+heights,style=[('BACKGROUND',(0,0),(-1,0),GREEN),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.35,LINE),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)])
   if section=='Summary':
    for ri,row in enumerate(data):
     for ci,cell in enumerate(row):
      style=ParagraphStyle('SummaryCell',parent=S['tablebold' if ri==0 or ci==0 or batch[ri-1][0]=='Total' else 'table'],alignment=0 if ci==0 else 1,textColor=colors.white if ri==0 else colors.black)
      row[ci]=Paragraph(esc(rows[0][ci] if ri==0 else batch[ri-1][ci]),style)
    t=Table(data,colWidths=colwidths,rowHeights=[23]+heights,style=[('BACKGROUND',(0,0),(-1,0),GREEN),('BACKGROUND',(1,0),(1,0),colors.HexColor('#c42125')),('BACKGROUND',(2,0),(2,0),colors.HexColor('#e9ba18')),('BACKGROUND',(3,0),(3,0),colors.HexColor('#b8dfe9')),('BACKGROUND',(4,0),(4,0),colors.HexColor('#2d802e')),('LINEBELOW',(0,0),(-1,-1),.35,LINE),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)])

   _,h=t.wrap(WIDTH,10000);t.drawOn(c,LEFT,y-h)
  c.showPage();page+=1
  if not remaining:break
 c.save();return out.getvalue()

def contents(groups,doc,shift,company,year,first_page,summary_start,risk_start,repeat_start,repeat_count):
 out=BytesIO();c=canvas.Canvas(out,pagesize=A4);page=first_page;y=H-90;links=[]
 def begin():furniture(c,company,year,'Contents',page);c.setFillColor(GREEN);c.setFont('Mock-Bold',22);c.drawString(LEFT,H-80,'Table of Contents')
 def row(label,start,end,indent=0,bold=False):
  nonlocal page,y
  if y<75:c.showPage();page+=1;y=H-112;begin()
  c.setFont('Mock-Bold' if bold else 'Mock',10);c.setFillColor(GREEN if bold else colors.black);c.drawString(LEFT+indent,y,label);c.drawRightString(RIGHT,y,str(start) if start==end else f'{start}–{end}');links.append({'page':page,'target':start,'rect':[LEFT,y-3,RIGHT,y+11]});y-=21 if bold else 18
 begin();y=H-114
 row('Summary of results',summary_start,summary_start);row('Department risk chart',risk_start,risk_start);row('Repeat issues',repeat_start,repeat_start+repeat_count-1);y-=6
 prev=None
 for key in groups:
  dept,area=key;values=doc.areas[key]
  if dept!=prev:
   deptpages=[p for k,ps in doc.areas.items() if k[0]==dept for p in ps];row(dept,min(deptpages)+shift,max(deptpages)+shift,bold=True);prev=dept
  row(dept+' - '+area,min(values)+shift,max(values)+shift,12)
 c.save();return out.getvalue(),links

def repeat_groups(records,doc,shift):
 groups=OrderedDict()
 for rec in records:
  if not rec['repeat']:continue
  key=(rec['dept'],rec['title'].casefold() if not rec['multi'] or rec['entry'].get('findingTitle') else rec['id'])
  g=groups.setdefault(key,{'dept':rec['dept'],'title':rec['title'],'areas':[],'pages':set()})
  if rec['area'] not in g['areas']:g['areas'].append(rec['area'])
  g['pages'].update(page+shift for page in doc.pages_by_id[rec['id']])
 return list(groups.values())

def build(payload,legacy):
 global YEAR,old,DRAFT
 old=legacy
 DRAFT=payload.get('draftReport') is True
 PHOTOS.clear()
 entries=[e for e in payload.get('entries',[]) if (e.get('status')=='Draft')==DRAFT]
 if not entries:raise ValueError('No findings in the selected report mode.')
 YEAR=old.annual_year(payload,entries);settings=payload.get('reportSettings') or {};company=str(payload.get('auditEntity') or settings.get('auditClientName') or 'Audit')
 if any(e.get('entity') and e['entity']!=company for e in entries):raise ValueError('Export one company at a time.')
 old.source_integrity(payload,entries)
 records=[map_entry(e,i) for i,e in enumerate(entries)]
 records.sort(key=lambda x:(old.audit_area_sort_key(x['entry'])[:3],x['good'],PRIORITY.get(x['priority'],4),x['entry'].get('capturedAt') or '',x['id']))
 body,doc,groups=body_pdf(records,company,YEAR);assert len(doc.starts)==len(records)
 original_images=[]
 for rec in records:
  e=rec['entry'];original_images.extend(i.get('dataUrl') or i.get('url') for i in e.get('observationImages') or [])
  if not e.get('observationImages') and (e.get('photoUrl') or e.get('photoDataUrl')):original_images.append(e.get('photoDataUrl') or e.get('photoUrl'))
  for a in e.get('actions') or []:
   for response in a.get('responses') or []:original_images.extend(i.get('dataUrl') or i.get('url') for i in response.get('images') or [])
 assert Counter(original_images)==Counter(PHOTOS),'Evidence count mismatch'
 departments=OrderedDict((x['dept'],[]) for x in records)
 for rec in records:departments[rec['dept']].append(rec)
 missing_type=sum(x['unclassified'] for x in records);recommendations=sum(sum(bool(str(a.get('description') or '').strip()) for a in x['entry'].get('actions') or []) for x in records)
 toc_count=2;repeat_count=3;summary_count=1
 for _ in range(8):
  shift=1+toc_count+summary_count+1+repeat_count;summary_start=2+toc_count;risk_start=summary_start+summary_count;repeat_start=risk_start+1
  rg=repeat_groups(records,doc,shift)
  rows=[['Department','High','Medium','Low','Good points','Repeat','Page']]
  totals=Counter()
  for dept,recs in departments.items():
   cnt=Counter('Good point' if x['good'] else x['priority'] for x in recs);high=cnt['High']+cnt['Critical'];rep=sum(g['dept']==dept for g in rg);gp=str(cnt['Good point']) if not any(x['unclassified'] for x in recs) else '—';start=min(doc.starts[x['id']] for x in recs)+shift
   rows.append([dept,high,cnt['Medium'],cnt['Low'],gp,rep,start]);totals.update({'High':high,'Medium':cnt['Medium'],'Low':cnt['Low'],'Good point':cnt['Good point'],'Repeat':rep})
  rows.append(['Total',totals['High'],totals['Medium'],totals['Low'],'—' if missing_type else totals['Good point'],totals['Repeat'],''])
  intro=str(len(departments))+' departments audited at '+company
  summary=table_pages(rows,company,YEAR,'Summary',summary_start,[142,45,50,35,66,48,WIDTH-386], 'Summary of results',intro,[(len(records),'findings recorded'),(totals['High'],'rated High / Critical'),(len(rg),'repeat issues listed'),(recommendations,'recommendations')])
  rc=len(PdfReader(BytesIO(summary)).pages)
  repeat_rows=[['No.','Department','Repeat issue','Audit areas','Pages']]+[[i,g['dept'],g['title'],', '.join(g['areas']),text_range(g['pages'])] for i,g in enumerate(rg,1)]
  if not rg:repeat_rows.append(['','—','No findings marked as repeat issues.','',''])
  repeat=table_pages(repeat_rows,company,YEAR,'Repeat issues',repeat_start,[25,74,190,100,WIDTH-389],'Repeat issues','Each title is listed once within its department, with every audit area and report page where it appears. New fields take precedence; legacy repeat wording is used where these fields are unset.')
  pc=len(PdfReader(BytesIO(repeat)).pages)
  toc,links=contents(groups,doc,shift,company,YEAR,2,summary_start,risk_start,repeat_start,repeat_count);tc=len(PdfReader(BytesIO(toc)).pages)
  if (tc,pc,rc)==(toc_count,repeat_count,summary_count):break
  toc_count,repeat_count,summary_count=tc,pc,rc
 else:raise ValueError('Front-matter pagination did not converge')
 cover=BytesIO();c=canvas.Canvas(cover,pagesize=A4);old.report_cover(c,company,YEAR,DRAFT,settings);c.save()
 chart_entries=[dict(x['entry'],finding='1. Saved finding') for x in records if not x['good']];risk,_=old.risk_chart_pages(dict(old.report_summary(chart_entries),saved_findings=True),company,YEAR,DRAFT,settings,risk_start)
 w=PdfWriter();w.append(PdfReader(BytesIO(cover.getvalue())),import_outline=False);w.append(PdfReader(BytesIO(toc)),import_outline=False);w.append(PdfReader(BytesIO(summary)),import_outline=False);w.append(PdfReader(BytesIO(risk)),import_outline=False);w.append(PdfReader(BytesIO(repeat)),import_outline=False)
 assert len(w.pages)==shift
 for page in PdfReader(BytesIO(body)).pages:
  w.add_page(page);num=BytesIO();c=canvas.Canvas(num,pagesize=A4);c.setFillColor(GREEN);c.setFont('Mock-Bold',9);c.drawRightString(RIGHT,25,str(len(w.pages)));c.save();w.pages[-1].merge_page(PdfReader(BytesIO(num.getvalue())).pages[0])
 for link in links:w.add_annotation(link['page']-1,Link(rect=link['rect'],target_page_index=link['target']-1,fit=Fit.fit()))
 parents={}
 for key in groups:
  target=min(doc.areas[key])+shift-1
  if key[0] not in parents:parents[key[0]]=w.add_outline_item(key[0],target)
  w.add_outline_item(key[1],target,parent=parents[key[0]])
 w.add_outline_item('Summary of results',summary_start-1);w.add_outline_item('Repeat issues',repeat_start-1)
 w.add_metadata({'/Title':company+' - '+YEAR+(' Draft' if DRAFT else ' Finalised')+' Audit Report','/AuditReportMode':'draft' if DRAFT else 'final','/AuditNumberedPoints':str(old.report_summary(entries)['points']),'/AuditSections':str(len(entries)),'/AuditChartPages':'1','/AuditReportYear':YEAR,'/AuditFindings':str(len(records)),'/AuditGoodPointClassificationMissing':str(missing_type)})
 out=BytesIO();w.write(out)
 return out.getvalue()

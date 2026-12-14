import unittest,importlib.util,io,base64,tempfile,os,hashlib,json,re
from pathlib import Path
from pypdf import PdfReader,PdfWriter
from PIL import Image
spec=importlib.util.spec_from_file_location('annual_renderer',Path(__file__).resolve().parents[1]/'standalone-audit/render_source_report.py');r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)

def photo(label='Fixed drain'):
    data=io.BytesIO();Image.new('RGB',(640,480),'#648e6b').save(data,format='PNG')
    return dict(dataUrl='data:image/png;base64,'+base64.b64encode(data.getvalue()).decode(),description=label)
def row(i,department='Fleet',year='2026',status='Draft',**extra):
    return dict(id=str(i),department=department,entity='Synthetic Estate',auditYear=year,status=status,priority='High',finding='1. First observation (Image 1).\n2. Second observation.',impact='Test impact',actions=[],observationImages=[photo()],**extra)
def render(entries,draft=True,year='2026',**extra):
    return PdfReader(io.BytesIO(r.build(dict(entries=entries,draftReport=draft,reportYear=year,auditEntity='Synthetic Estate',reportSettings={'auditReportTitle':'2025 Internal Audit Report'},**extra))))
def text(pdf):return '\n'.join(page.extract_text() for page in pdf.pages)

class AnnualReportTests(unittest.TestCase):
 def test_numbered_points_exclude_refs_dates_recommendations_and_count_restarted_lists(self):
    self.assertEqual(r.numbered_points('1. A (Image 1, 2)\n2026 audit\n2. B\n- Bullet\nLocation 2\n1. C'),3)
    summary=r.report_summary([dict(department='A',priority='High',finding='1. A\n2. B',recommendation='1. R\n2. S'),dict(department='A',priority='Medium',finding='1. C'),dict(department='B',priority='Low',finding='Unnumbered')])
    self.assertEqual(summary['points'],3);self.assertEqual(summary['risks']['High'],2);self.assertEqual(summary['risks']['Medium'],1);self.assertEqual(summary['unnumbered'],1)
 def test_same_format_draft_and_final_year_rollover_mode_isolation(self):
    for year in ['2026','2027']:
     for draft in [True,False]:
      chosen=row(1,year=year,status='Draft' if draft else 'Open');other=row(2,year=year,status='Open' if draft else 'Draft');chosen['finding']='1. CHOSEN_ONLY\n2. Another point';other['finding']='1. DO_NOT_EXPORT'
      pdf=render([chosen,other],draft,year);t=text(pdf)
      self.assertIn('Detailed Table of Contents',t);self.assertIn('Overall Audit Findings',t);self.assertIn('2 numbered observation points',t);self.assertIn('CHOSEN_ONLY',t);self.assertNotIn('DO_NOT_EXPORT',t)
      self.assertEqual(pdf.metadata['/AuditReportYear'],year);self.assertEqual(pdf.metadata['/AuditReportMode'],'draft' if draft else 'final');self.assertEqual(pdf.metadata['/AuditNumberedPoints'],'2');self.assertIn(year,t);self.assertIn('I N T E R N A L',t)
      if draft:self.assertTrue(all('DRAFT - FOR REVIEW ONLY' in p.extract_text() for p in pdf.pages[1:]))
      else:self.assertNotIn('DRAFT',t);self.assertTrue(all(year+' FINALISED AUDIT REPORT' in p.extract_text() for p in pdf.pages[1:]))
 def test_one_company_and_one_year_required(self):
    with self.assertRaises(ValueError):render([row(1),row(2,year='2027')])
    bad=row(1);bad['entity']='Another Estate'
    with self.assertRaises(ValueError):render([bad])
 def test_detailed_links_and_ranges_match_real_finding_pages(self):
    pdf=render([row(1,'Security'),row(2,'Accounts'),row(3,'Accounts')]);t=text(pdf)
    starts={}
    for i,page in enumerate(pdf.pages):
     match=re.search(r'Draft finding (\d+)\s*\|',page.extract_text())
     if match:starts[int(match[1])]=i
    self.assertEqual(len(starts),3);targets=[]
    for page in pdf.pages:
     for annotation in page.get('/Annots',[]):
      dest=annotation.get_object().get('/Dest')
      if dest:
       ref=dest[0];idx=ref if isinstance(ref,int) else next(i for i,p in enumerate(pdf.pages) if p.indirect_reference==ref);targets.append(idx)
    self.assertEqual(len(targets),4) # Two department/area groups + risk summary + repeat issues.
    self.assertTrue(set(targets).intersection(starts.values()));self.assertLess(t.index('Accounts'),t.index('Security'))
 def test_photos_comments_responses_and_reopening_history_preserved(self):
    entry=row(1,status='Open');entry['actions']=[dict(id='a',description='Complete repair',owner='Tester',status='Open',reopenHistory=[{'type':'reopened','actor':'milo','at':'2026-11-27','reason':'HISTORY_REASON','from':{'status':'Closed','owner':'Original','dueDate':'2026-01-01'},'to':{'status':'Open','owner':'Tester','dueDate':'2027-01-01'}}],responses=[dict(author='Tester',text='RESPONSE_TEXT',images=[photo('RESPONSE_IMAGE_COMMENT')])])]
    pdf=render([entry],False);t=text(pdf)
    for word in ['Fixed drain','Complete repair','RESPONSE_TEXT','RESPONSE_IMAGE_COMMENT','HISTORY_REASON','milo','Original']:self.assertIn(word,t)
    self.assertEqual(t.count('Complete repair'),1)
 def test_many_photos_and_long_comments_remain_in_report(self):
    entry=row(1);entry['finding']='1. Many images (Images 1-12).\n2. More observations.';entry['observationImages']=[photo(f'CAPTION_{n}') for n in range(1,13)]
    pdf=render([entry]);t=text(pdf)
    for n in range(1,13):self.assertIn(f'CAPTION_{n}',t)
    self.assertNotIn('Matching evidence',t)
 def test_chart_bounds_collisions_single_page_and_counts(self):
    entries=[dict(department=f'Dept {i:02}',finding='\n'.join(f'{n}. Point' for n in range(1,i+2)),priority=['Low','Medium','High','Critical'][i%4]) for i in range(24)]
    summary=r.report_summary(entries);raw,positions=r.risk_chart_pages(summary,'Synthetic','2027',True,{},2)
    self.assertEqual(len(PdfReader(io.BytesIO(raw)).pages),1);self.assertEqual(len(positions),24)
    self.assertEqual(sum(g['total'] for g in summary['departments']),sum(range(1,25)))
 def test_contents_group_department_and_area_without_finding_titles(self):
    rows=[row(1,'Accounts',area='Finance'),row(2,'Accounts',area='Store'),row(3,'Accounts',area='Finance')]
    pdf=render(rows);toc='\n'.join(p.extract_text() for p in pdf.pages if 'Detailed Table of Contents' in p.extract_text())
    self.assertEqual(toc.count('Accounts - Finance'),1);self.assertEqual(toc.count('Accounts - Store'),1)
    self.assertNotIn('First observation',toc);self.assertEqual(sum(len(p.get('/Annots',[])) for p in pdf.pages),4)
 def test_eleven_departments_chart_stays_one_page_in_both_modes(self):
    for draft in [True,False]:
     pdf=render([row(i,f'Department {i}',status='Draft' if draft else 'Open') for i in range(11)],draft)
     self.assertEqual(pdf.metadata['/AuditChartPages'],'1')
     chart=[p for p in pdf.pages if 'Overall Audit Findings' in p.extract_text()]
     self.assertEqual(len(chart),1)
     for i in range(11):self.assertIn(f'Department {i}',' '.join(chart[0].extract_text().split()))
 def test_single_photo_and_odd_last_photo_are_centred(self):
    styles=r.getSampleStyleSheet();styles.add(r.ParagraphStyle(name='Caption',alignment=1))
    for count in [1,3]:
     story=[];r.append_image_grid(story,list(enumerate([photo() for _ in range(count)],1)),styles)
     self.assertEqual(story[-1].hAlign,'CENTER');self.assertEqual(len(story[-1]._colWidths),1)
     if count==3:self.assertEqual(len(story[0]._colWidths),2)
 def test_rendered_photo_centres_match_caption_centres(self):
    import pdfplumber
    for count in [1,2,3]:
     entry=row(1);entry['finding']='1. Evidence (Images '+', '.join(str(i) for i in range(1,count+1))+').'
     entry['observationImages']=[photo('') for _ in range(count)]
     # Portrait images expose the default LEFT table-cell alignment clearly.
     data=io.BytesIO();Image.new('RGB',(160,500),'#648e6b').save(data,format='PNG')
     for image in entry['observationImages']:image['dataUrl']='data:image/png;base64,'+base64.b64encode(data.getvalue()).decode()
     raw=r.build(dict(entries=[entry],draftReport=True,reportYear='2026',auditEntity='Synthetic Estate'))
     checked=0
     with pdfplumber.open(io.BytesIO(raw)) as pdf:
      for page in pdf.pages:
       images=[i for i in page.images if i['height']>100]
       words=page.extract_words()
       for image in images:
        labels=[w for w in words if w['text']=='Image' and 0<=w['top']-image['bottom']<20 and image['x0']-100<w['x0']<image['x1']+100]
        self.assertEqual(len(labels),1)
        label=labels[0];number=next(w for w in words if abs(w['top']-label['top'])<1 and 0<w['x0']-label['x1']<8)
        self.assertAlmostEqual((image['x0']+image['x1'])/2,(label['x0']+number['x1'])/2,delta=.2);checked+=1
     self.assertEqual(checked,count)
 def test_cover_template_company_year_and_mode(self):
    for year in ['2026','2027']:
     for draft in [True,False]:
      pdf=render([row(1,year=year,status='Draft' if draft else 'Open')],draft,year)
      cover=pdf.pages[0].extract_text();self.assertIn('Synthetic Estate',cover);self.assertIn(year,cover)
      self.assertIn('D R A F T' if draft else 'F I N A L',cover)
      self.assertIn('For review only' if draft else 'Finalised report',cover)
      self.assertNotIn('D R A F T' if not draft else 'F I N A L',cover)
 def test_export_image_resolution_is_bounded_and_original_unchanged(self):
    source=io.BytesIO();Image.new('RGB',(3000,4000),'#648e6b').save(source,format='JPEG',quality=95)
    original=source.getvalue();item={'dataUrl':'data:image/jpeg;base64,'+base64.b64encode(original).decode()}
    image=r.evidence_image(item,compact=True)
    self.assertEqual((image.imageWidth,image.imageHeight),(900,1200))
    self.assertEqual(base64.b64decode(item['dataUrl'].split(',')[1]),original)
    rendered=io.BytesIO();c=r.canvas.Canvas(rendered);image.drawOn(c,0,0);c.save()
    pdf=PdfReader(io.BytesIO(rendered.getvalue()));objects=pdf.pages[0]['/Resources']['/XObject'].values()
    self.assertTrue(all('/ASCII85Decode' not in str(o.get_object().get('/Filter')) for o in objects))
 def test_generated_observation_title_is_not_repeated_under_finding_heading(self):
    for draft in [True,False]:
     entry=row(1,status='Draft' if draft else 'Open');entry['finding']='1. Availability of light vehicles.\n2. Other observations.'
     pdf=render([entry],draft);body=next(p.extract_text() for p in pdf.pages if ('Draft finding 1' if draft else 'Finding 1') in p.extract_text())
     self.assertEqual(body.count('Availability of light vehicles'),1)
     before_observations=body.split('Observations / Findings')[0]
     self.assertNotIn('Availability of light vehicles',before_observations)
     self.assertIn('Company: Synthetic Estate',before_observations)
 def test_repeat_issues_match_observations_only_and_follow_chart(self):
    for draft in [True,False]:
     entry=row(1,status='Draft' if draft else 'Open');entry['finding']='1. First point.\nRepeat ISSUE: repair still outstanding (Images 1, 2).\n2. Normal finding.\n3. Another repeat issues item.';entry['location']='SECRET_LOCATION';entry['recommendation']='Recommendation only repeat issue'
     pdf=render([entry],draft);pages=[p.extract_text() for p in pdf.pages]
     chart=next(i for i,t in enumerate(pages) if 'Overall Audit Findings' in t);repeat=pages[chart+1]
     self.assertIn('Repeat Issues by Department:',repeat);self.assertIn('First point',repeat);self.assertIn('Another item',repeat)
     for excluded in ['Normal finding','SECRET_LOCATION','Images 1','Recommendation only']:self.assertNotIn(excluded,repeat)
     self.assertEqual(len(r.repeat_issue_groups([entry])['Fleet']),2)
     self.assertEqual(r.repeat_issue_groups([dict(finding='1. Not repeated.',recommendation='repeat issue')]),{})
 def test_repeat_issues_long_table_paginates_with_contents_links(self):
    e=row(1);e['finding']='\n'.join(f'{i}. Unique topic {i} repeat issue '+('Unresolved upkeep. '*15) for i in range(1,35))
    pdf=render([e]);pages=[p.extract_text() for p in pdf.pages];chart=next(i for i,t in enumerate(pages) if 'Overall Audit Findings' in t)
    finding=next(i for i,t in enumerate(pages) if 'Draft finding 1' in t)
    self.assertGreater(finding-chart,2);self.assertIn('34.',pages[finding-1]);self.assertIn('Repeat issues',pages[1])
 def test_similar_repeat_topics_combine_only_within_department(self):
    groups={'Plantation':['Wire mesh not fixed properly. Repeat issue.','Wire mesh left open. Repeat issue.','Wire mesh too tight. Repeat issue.','Volunteer oil palms not removed. Repeat issue.'], 'Other':['Wire mesh left open. Repeat issue.'], 'Unknown':['Repeated original heading. Repeat issue.','Repeated original heading. Repeat issue.','Different problem. Repeat issue.']}
    result=r.consolidate_repeat_issues(groups)
    self.assertEqual(len(result['Plantation']),3);self.assertEqual(len(result['Other']),1);self.assertEqual(len(result['Unknown']),2)
    self.assertTrue(any('too tightly' in issue for issue in result['Plantation']))
    self.assertEqual(r.consolidate_repeat_issues({'Plantation':['VOPs remain. Repeat issue.']})['Plantation'],['Volunteer oil palms are not being removed during upkeep rounds.'])
    raw=r.repeat_issue_pages(result,'Test','2026',True,{},5);rendered=''.join(p.extract_text() for p in PdfReader(io.BytesIO(raw)).pages);self.assertNotIn('Not recorded',rendered)
 def test_historical_explanations_do_not_create_current_repeat_topics(self):
    groups={'Fleet':['Faulty lamps were noted. This is a repeat issue, as the previous report raised dusty air filters.']}
    result=r.consolidate_repeat_issues(groups)['Fleet'];self.assertEqual(len(result),1);self.assertIn('lamps',result[0]);self.assertNotIn('filter',result[0])
 def test_consolidated_format_across_companies_years_and_modes(self):
    for company in ['JB FARMS ORE Plantation','JB FARMS OBAN Plantation','Another Estate']:
     for year in ['2025','2026','2027','2028']:
      for draft in [True,False]:
       chosen=row(1,'Plantation',year,status='Draft' if draft else 'Closed');chosen['entity']=company;chosen['finding']='1. Wire mesh not fixed properly. Repeat issue.\n2. Wire mesh left open. Repeat issue.\n3. Wire mesh too tight. Repeat issue.'
       excluded=row(2,'Other',year,status='Open' if draft else 'Draft');excluded['entity']=company;excluded['finding']='1. EXCLUDED_MODE Repeat issue.'
       pdf=PdfReader(io.BytesIO(r.build(dict(entries=[chosen,excluded],draftReport=draft,reportYear=year,auditEntity=company))))
       texts=[p.extract_text() for p in pdf.pages];chart=next(i for i,t in enumerate(texts) if 'Overall Audit Findings' in t);repeat=texts[chart+1]
       self.assertIn('Repeat Issues by Department:',repeat);self.assertEqual(repeat.count('not properly secured'),1);self.assertEqual(repeat.count('too tightly'),1);self.assertNotIn('EXCLUDED_MODE',repeat)
       self.assertIn(company,repeat);self.assertEqual(pdf.metadata['/AuditReportYear'],year)
       self.assertIn('Repeat issues',texts[1]);self.assertTrue(any(('Draft finding 1' if draft else 'Finding 1') in t for t in texts[chart+2:]))
       if not draft:self.assertNotIn('DRAFT',''.join(texts));self.assertIn('F I N A L',texts[0])
 def test_download_sorts_and_labels_audit_areas_across_companies_years_and_modes(self):
    for company in ['JB FARMS OBAN Plantation','JB FARMS ORE Plantation','Another Estate']:
     for year in ['2025','2026','2027','2028']:
      for draft in [True,False]:
       entries=[]
       for i,area in enumerate(['Area 10','2019A','Area 2','2018','2019A','']):
        e=row(i,'HRA',year=year,status='Draft' if draft else 'Closed',area=area);e['entity']=company;e['finding']=f'1. AREA_MARKER_{i}';entries.append(e)
       pdf=PdfReader(io.BytesIO(r.build(dict(entries=entries,draftReport=draft,reportYear=year,auditEntity=company))))
       pages=[p.extract_text() for p in pdf.pages];finding_pages=[t for t in pages if re.search(r'(?:Draft finding|Finding) \d+ \|',t)]
       self.assertEqual(len(finding_pages),6)
       for page,i in zip(finding_pages,[3,1,4,2,0,5]):
        self.assertIn(f'AREA_MARKER_{i}',page);self.assertIn('Audit area: '+(entries[i]['area'] or 'Not specified'),page);self.assertIn(company,page)
       self.assertIn('HRA - 2018',finding_pages[0]);self.assertIn('HRA - 2019A',finding_pages[1]);self.assertEqual(pdf.metadata['/AuditReportYear'],year)
 def test_imported_narrative_regenerated_without_modifying_original_pdf(self):
    with tempfile.TemporaryDirectory() as folder:
     writer=PdfWriter();writer.add_blank_page(width=595,height=842);original=Path(folder)/'original.pdf'
     with original.open('wb') as f:writer.write(f)
     before=original.read_bytes();digest=hashlib.sha256(before).hexdigest()
     e=row('unused',status='Open');e['id']='oban_2026_issue_01';e['sourceReport']=dict(sha256=digest,originalRecommendation='ORIGINAL_RECOMMENDATION',managementResponse='ORIGINAL_MANAGEMENT_RESPONSE',timeline='Original timeline',tables=[{'rows':[['Evidence','Value'],['ORIGINAL_TABLE','Retained']]}])
     baseline=[e['department'],e['priority'],e['finding'],e['impact'],e['sourceReport']['originalRecommendation'],e['sourceReport']['managementResponse']]
     report=dict(year='2026',sha256=digest,pageCount=1,issueCount=1,sectionHashes={e['id']:hashlib.sha256(json.dumps(baseline,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()})
     pdf=render([e],False,sourceReport=report,sourceDirectory=folder);t=text(pdf)
     self.assertIn('Detailed Table of Contents',t)
     for phrase in ['ORIGINAL_RECOMMENDATION','ORIGINAL_MANAGEMENT_RESPONSE','ORIGINAL_TABLE']:self.assertIn(phrase,t)
     self.assertEqual(original.read_bytes(),before)
if __name__=='__main__':unittest.main()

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
      self.assertIn('Table of Contents',t);self.assertIn('Overall Audit Findings',t);self.assertIn('2 numbered observation points',t);self.assertIn('CHOSEN_ONLY',t);self.assertNotIn('DO_NOT_EXPORT',t)
      self.assertEqual(pdf.metadata['/AuditReportYear'],year);self.assertEqual(pdf.metadata['/AuditReportMode'],'draft' if draft else 'final');self.assertEqual(pdf.metadata['/AuditNumberedPoints'],'2');self.assertIn(year,t);self.assertIn('I N T E R N A L',t)
      if draft:self.assertTrue(all('DRAFT - FOR REVIEW ONLY' in p.extract_text() for p in pdf.pages[1:]))
      else:self.assertNotIn('DRAFT',t);self.assertTrue(all(year+' FINALISED AUDIT REPORT' in p.extract_text() for p in pdf.pages[1:]))
 def test_one_company_and_one_year_required(self):
    with self.assertRaises(ValueError):render([row(1),row(2,year='2027')])
    bad=row(1);bad['entity']='Another Estate'
    with self.assertRaises(ValueError):render([bad])
 def test_detailed_links_and_ranges_match_real_finding_pages(self):
    pdf=render([row(1,'Security'),row(2,'Accounts'),row(3,'Accounts')]);targets=[]
    for page in pdf.pages:
     for annotation in page.get('/Annots',[]):
      dest=annotation.get_object().get('/Dest')
      if dest:
       ref=dest[0];idx=ref if isinstance(ref,int) else next(i for i,p in enumerate(pdf.pages) if p.indirect_reference==ref);targets.append(idx)
    self.assertEqual(len(targets),7) # Summary, risk, repeats, and department/area links.
    self.assertTrue(all(0<=i<len(pdf.pages) for i in targets))
    self.assertIn('Accounts, Not specified',pdf.pages[targets[3]].extract_text())
    self.assertIn('Security, Not specified',pdf.pages[targets[-1]].extract_text())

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
    pdf=render(rows);toc='\n'.join(p.extract_text() for p in pdf.pages if 'Table of Contents' in p.extract_text())
    self.assertEqual(toc.count('Accounts - Finance'),1);self.assertEqual(toc.count('Accounts - Store'),1)
    self.assertNotIn('First observation',toc);self.assertEqual(sum(len(p.get('/Annots',[])) for p in pdf.pages),6)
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
     entry=row(1,status='Draft' if draft else 'Open');entry['finding']='1. Availability of light vehicles. Other details (Image 1).'
     pdf=render([entry],draft);body=next(p.extract_text() for p in pdf.pages if 'High priority' in p.extract_text())
     self.assertEqual(body.count('Availability of light vehicles'),1)
     self.assertIn('Other details (Image 1)',body);self.assertIn('Finding',body)
     entry['finding']='1. Availability of light vehicles.\n2. Other observations.'
     pdf=render([entry],draft);body=next(p.extract_text() for p in pdf.pages if 'High priority' in p.extract_text())
     self.assertIn('multiple observations',body);self.assertEqual(body.count('Availability of light vehicles'),1)

 def test_reference_table_filters_groups_and_retains_all_source_numbers(self):
    entries=[dict(department='Fleet',finding='1. Faulty lamps (Images 1, 2). More detail. This is a repeat issue.\n2. Generic repeat issue wording must not qualify.\n3. Faulty lamps. This is a related repeat issue.'),dict(department='Fleet',finding='2. Faulty lamps. THIS IS A REPEAT ISSUE.'),dict(department='Other',finding='1. Faulty lamps. This is a repeat issue.')]
    groups=r.repeat_issue_groups(entries)
    self.assertEqual(len(groups['Fleet']),1);self.assertEqual(groups['Fleet'][0]['title'],'Faulty lamps');self.assertEqual(groups['Fleet'][0]['refs'],[(1,1),(1,3),(2,2)]);self.assertEqual(groups['Fleet'][0]['count'],3)
    self.assertEqual(len(groups['Other']),1);self.assertEqual(groups['Other'][0]['refs'],[(3,1)])
    self.assertEqual(r.repeat_issue_groups([dict(finding='1. Normal.',recommendation='This is a repeat issue.')]),{})
 def test_repeat_reference_format_in_draft_final_companies_and_years(self):
    for company in ['JB FARMS ORE Plantation','JB FARMS OBAN Plantation','Another Estate']:
     for year in ['2025','2026','2027','2028']:
      for draft in [True,False]:
       e=row(1,'Fleet',year=year,status='Draft' if draft else 'Closed');e.update(entity=company,findingTitle='Faulty lamps',findingType='Issue',repeatIssue=True,area='Workshop',previousYearFinding='Previously raised.',finding='1. Faulty lamps (Image 1). Current details.');e['location']='SECRET_LOCATION'
       other=row(2,year=year,status='Open' if draft else 'Draft');other['entity']=company;other['finding']='1. EXCLUDED_MODE.'
       pdf=PdfReader(io.BytesIO(r.build(dict(entries=[e,other],draftReport=draft,reportYear=year,auditEntity=company))))
       texts=[p.extract_text() for p in pdf.pages];chart=next(i for i,t in enumerate(texts) if 'Overall Audit Findings' in t);repeat=texts[chart+1]
       for label in ['Repeat issues','Pages','Audit areas','No.','Workshop','Faulty lamps']:self.assertIn(label,repeat)
       self.assertEqual(repeat.count('Faulty lamps'),1);bodypage=next(i for i,t in enumerate(texts) if 'High priority' in t)
       self.assertRegex(repeat,r'\b'+str(bodypage+1)+r'\b')
       for forbidden in ['Image 1','SECRET_LOCATION','EXCLUDED_MODE']:self.assertNotIn(forbidden,repeat)
       self.assertEqual(pdf.metadata['/AuditReportYear'],year);self.assertIn(company,repeat);self.assertIn('Repeat issues',texts[1]);self.assertIn('Last year',texts[bodypage])
       if not draft:self.assertNotIn('DRAFT',''.join(texts))

 def test_reference_rows_never_split_and_headers_repeat(self):
    e=row(1);e['finding']='\n'.join(f'{i}. UNIQUE_TITLE_{i}. This is a repeat issue.' for i in range(1,100))
    groups=r.repeat_issue_groups([e]);pdf=PdfReader(io.BytesIO(r.repeat_issue_pages(groups,'Test','2026',True,{},5)))
    self.assertGreater(len(pdf.pages),1)
    seen=set()
    for page in pdf.pages:
     t=' '.join(page.extract_text().split());self.assertIn('Reference',t)
     for number in re.findall(r'UNIQUE_TITLE_(\d+)',t):
      self.assertIn('Issue 1, Finding '+number,t);seen.add(int(number))
    self.assertEqual(seen,set(range(1,100)))
 def test_no_repeat_matches_still_has_summary_and_new_page(self):
    pdf=render([row(1)]);pages=[p.extract_text() for p in pdf.pages];chart=next(i for i,t in enumerate(pages) if 'Overall Audit Findings' in t)
    self.assertIn('No findings marked as repeat issues.',pages[chart+1]);self.assertIn('Summary of results',text(pdf))
 def test_download_sorts_and_labels_audit_areas_across_companies_years_and_modes(self):
    for company in ['JB FARMS OBAN Plantation','JB FARMS ORE Plantation','Another Estate']:
     for year in ['2025','2026','2027','2028']:
      for draft in [True,False]:
       entries=[]
       for i,area in enumerate(['Area 10','2019A','Area 2','2018','2019A','']):
        e=row(i,'HRA',year=year,status='Draft' if draft else 'Closed',area=area);e['entity']=company;e['finding']=f'1. AREA_MARKER_{i}';entries.append(e)
       pdf=PdfReader(io.BytesIO(r.build(dict(entries=entries,draftReport=draft,reportYear=year,auditEntity=company))))
       body=' '.join(p.extract_text() for p in pdf.pages[5:]);positions=[body.index(f'AREA_MARKER_{i}') for i in [3,1,4,2,0,5]]
       self.assertEqual(positions,sorted(positions))
       for area in ['2018','2019A','Area 2','Area 10','Not specified']:self.assertIn('HRA, '+area,body)
       self.assertEqual(pdf.metadata['/AuditReportYear'],year)

 def test_imported_narrative_regenerated_without_modifying_original_pdf(self):
    with tempfile.TemporaryDirectory() as folder:
     writer=PdfWriter();writer.add_blank_page(width=595,height=842);original=Path(folder)/'original.pdf'
     with original.open('wb') as f:writer.write(f)
     before=original.read_bytes();digest=hashlib.sha256(before).hexdigest()
     e=row('unused',status='Open');e['id']='oban_2026_issue_01';e['sourceReport']=dict(sha256=digest,originalRecommendation='ORIGINAL_RECOMMENDATION',managementResponse='ORIGINAL_MANAGEMENT_RESPONSE',timeline='Original timeline',tables=[{'rows':[['Evidence','Value'],['ORIGINAL_TABLE','Retained']]}])
     baseline=[e['department'],e['priority'],e['finding'],e['impact'],e['sourceReport']['originalRecommendation'],e['sourceReport']['managementResponse']]
     report=dict(year='2026',sha256=digest,pageCount=1,issueCount=1,sectionHashes={e['id']:hashlib.sha256(json.dumps(baseline,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()})
     pdf=render([e],False,sourceReport=report,sourceDirectory=folder);t=text(pdf)
     self.assertIn('Table of Contents',t)
     for phrase in ['ORIGINAL_RECOMMENDATION','ORIGINAL_MANAGEMENT_RESPONSE','ORIGINAL_TABLE']:self.assertIn(phrase,t)
     self.assertEqual(original.read_bytes(),before)
 def test_new_fields_override_legacy_text_and_classification(self):
    entries=[]
    for i,title,kind,repeat in [(1,'Repeat title','Issue',True),(2,'Not repeated','Issue',False),(3,'Complete records','Good point',False)]:
     e=row(i,area='RO');e.update(findingTitle=title,findingType=kind,repeatIssue=repeat,previousYearFinding='PRIOR_YEAR_ONLY' if repeat else 'HIDDEN_NOTES',finding='1. Legacy title. Current condition. This is a repeat issue.');entries.append(e)
    pdf=render(entries);pages=[p.extract_text() for p in pdf.pages];repeat=next(t for t in pages if 'Audit areas' in t)
    self.assertIn('Repeat title',repeat);self.assertNotIn('Not repeated',repeat);self.assertNotIn('Complete records',repeat)
    body=' '.join(pages[5:]);self.assertIn('Good point',body);self.assertIn('PRIOR_YEAR_ONLY',body);self.assertNotIn('HIDDEN_NOTES',body)
    self.assertLess(body.index('Repeat title'),body.index('Complete records'));self.assertEqual(pdf.metadata['/AuditGoodPointClassificationMissing'],'0')
 def test_repeat_titles_combine_areas_and_actual_page_references(self):
    entries=[]
    for i,area in enumerate(['Area 1','Area 2']):
     e=row(i,area=area);e.update(findingTitle='Same title',findingType='Issue',repeatIssue=True);entries.append(e)
    pdf=render(entries);pages=[p.extract_text() for p in pdf.pages];repeat=next(t for t in pages if 'Audit areas' in t)
    self.assertEqual(repeat.count('Same title'),1);self.assertIn('Area 1, Area 2',repeat)
    starts=[i+1 for i,t in enumerate(pages) if 'High priority' in t]
    for n in starts:self.assertRegex(repeat,r'\b'+str(n)+r'\b')
 def test_continuation_labels_only_on_continuations_and_priority_order(self):
    first=row('a',area='RO');first.update(findingTitle='FIRST_LONG_TITLE',findingType='Issue',finding='CONTENT '*1000)
    second=row('b',area='RO');second.update(findingTitle='SECOND_TITLE',findingType='Issue',priority='Medium')
    pdf=render([second,first]);pages=[p.extract_text() for p in pdf.pages];body=' '.join(pages[5:]);self.assertLess(body.index('FIRST_LONG_TITLE'),body.index('SECOND_TITLE'))
    continued=[t for t in pages if 'FIRST_LONG_TITLE, continued' in t];self.assertTrue(continued)
    self.assertNotIn('SECOND_TITLE, continued',continued[0])
    first['finding']='Short body.';first['observationImages']=[];second['area']='Separate area'
    pdf=render([first,second]);self.assertNotIn('continued',text(pdf))
 def test_legacy_metadata_missing_is_disclosed_and_not_backfilled(self):
    import copy
    entry=row('legacy');original=copy.deepcopy(entry);pdf=render([entry]);self.assertEqual(entry,original)
    self.assertEqual(pdf.metadata['/AuditGoodPointClassificationMissing'],'1');self.assertIn('good points are not yet separated',text(pdf));self.assertIn('multiple observations',text(pdf))
 def test_repeat_table_long_rows_keep_title_and_page_reference_together(self):
    entries=[]
    for i in range(40):
     e=row(i,area=f'Area {i}');e.update(findingTitle=f'REPEAT_{i} '+('Long title words '*10),findingType='Issue',repeatIssue=True);entries.append(e)
    pdf=render(entries);pages=[p.extract_text() for p in pdf.pages];repeat_pages=[t for t in pages if 'Audit areas' in t];self.assertGreater(len(repeat_pages),1)
    for i in range(40):
     repeat=next(t for t in repeat_pages if f'REPEAT_{i} ' in t)
     bodypage=next(n+1 for n,t in enumerate(pages) if f'REPEAT_{i} ' in t and 'High priority' in t)
     self.assertRegex(repeat,r'\b'+str(bodypage)+r'\b')

if __name__=='__main__':unittest.main()

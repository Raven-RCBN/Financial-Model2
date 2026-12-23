import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs/promises';import os from 'node:os';import path from 'node:path';
import {applyAuditWrite} from '../audit/audit-permissions.mjs';import {normalizeAuditEntry,createAuditEntry} from '../audit/audit-store.mjs';import {prepareMobileWrite} from '../audit/mobile-sync.mjs';
const actor={userId:'creator',create:true,recommend:false},options={drafts:true,lockFinalized:true};
const fields={findingTitle:'Loose fruits not collected',findingType:'Good point',repeatIssue:true,previousYearFinding:'Raised in the previous audit; management committed to improve collection.'};
test('metadata persists on draft create/edit/finalise and normalisation without changing legacy entries',async()=>{
 const legacy=normalizeAuditEntry({finding:'Legacy observation'},'p');for(const key of Object.keys(fields))assert(!Object.hasOwn(legacy,key));
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),'audit-finding-metadata-'));process.env.AUDIT_DISABLE_SEED='1';
 try{
  const file=path.join(dir,'context.json');let entry=applyAuditWrite(actor,{id:'new',entity:'Estate',status:'Draft',finding:'Observation',...fields},null,options);entry=(await createAuditEntry(file,'p',entry)).entry;
  for(const [key,value] of Object.entries(fields))assert.deepEqual(entry[key],value);
  entry=applyAuditWrite(actor,{id:entry.id,operation:'save-draft',baseUpdatedAt:entry.updatedAt,status:'Draft',findingType:'Issue',repeatIssue:false},entry,options);assert.equal(entry.findingTitle,fields.findingTitle);assert.equal(entry.previousYearFinding,fields.previousYearFinding);assert.equal(entry.repeatIssue,false);
  entry=(await createAuditEntry(file,'p',entry)).entry;entry=applyAuditWrite(actor,{id:entry.id,operation:'save-draft',baseUpdatedAt:entry.updatedAt,status:'Open',repeatIssue:true},entry,options);entry=(await createAuditEntry(file,'p',entry)).entry;assert.equal(entry.status,'Open');assert.equal(entry.findingType,'Issue');assert.equal(entry.repeatIssue,true);assert.equal(entry.previousYearFinding,fields.previousYearFinding);
  const stored=JSON.parse(await fs.readFile(path.join(dir,'audit-entries.json'))).find(e=>e.id===entry.id);assert.equal(stored.findingTitle,fields.findingTitle);
  assert.throws(()=>applyAuditWrite({...actor,userId:'other'},{id:entry.id,status:'Draft',...fields},entry,options),e=>e.statusCode===403);
 }finally{await fs.rm(dir,{recursive:true,force:true});}
});
test('metadata rejects invalid enum/types and remains optional for existing web/mobile clients',()=>{
 for(const patch of [{findingType:'Other'},{repeatIssue:'Yes'},{findingTitle:[]},{previousYearFinding:12}])assert.throws(()=>applyAuditWrite(actor,{id:'bad',status:'Draft',...patch},null,options),e=>e.statusCode===400);
 const result=prepareMobileWrite(actor,{operationId:'metadata-mobile-0001',patch:{id:'mobile',status:'Draft',...fields}},null,options);assert.equal(result.entry.repeatIssue,true);
 assert.equal(applyAuditWrite(actor,{id:'legacy',status:'Draft'},null,options).status,'Draft');
});

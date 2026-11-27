import {canReopenActions,reopenAction,preserveActionHistory,assertNoImplicitReopen} from './action-reopen.mjs';
import {loadResponseDraft,writeResponseDraft,removeResponseDraft,prepareResponse} from './response-drafts.mjs';
import {assignedIssueScope,canViewIssue} from './issue-access.mjs';
import {passwordPage,passwordChallenges,forgotPasswordPage} from './password-flow.mjs';
import {smtpSend} from './notifications.mjs';
import {applyDeadlineStatus} from './deadline-status.mjs';
import {companyProfiles,companyReportSettings,saveCompanyProfile,validateCompanyFields} from './company-config.mjs';
import {entryTimeZone} from './timezone.mjs';
import {workflowOptions,enrollNotifications,notificationWorker} from './notifications.mjs';
import {indexedReportListing,allStandaloneEntries as allAuditEntries} from './query-store.mjs';
import {gzip} from 'node:zlib';
import {promisify} from 'node:util';
import {importSourceReports} from './scripts/import-source-reports.mjs';
import {auditCompanies,selectedCompany,companyEntries,reportListing} from './report-data.mjs';
import {loginPage,safeAuditReturn} from './login-page.mjs';
import http from 'node:http';
import crypto from 'node:crypto';
import fs from 'node:fs/promises';
import {existsSync} from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import {createAuditEntry,listAuditEntries,auditReportDefaults} from '../audit/audit-store.mjs';
import {authorizeDraftDeletion,auditIdentity,auditUserInCompany,auditAssignees,validateAuditAssignees,applyAuditWrite,hashAuditPassword,verifyAuditPassword} from '../audit/audit-permissions.mjs';
import {prepareMobileWrite} from '../audit/mobile-sync.mjs';

const __dirname=path.dirname(fileURLToPath(import.meta.url));
const assetRoot=existsSync(path.join(__dirname,'audit'))?__dirname:path.dirname(__dirname);
process.env.AUDIT_DISABLE_SEED='1';
if(process.env.AUDIT_MONGODB_URI)throw new Error('SQLite query indexing supports the JSON backend only; prepare a MongoDB query adapter before enabling MongoDB.');
const dataDir=path.resolve(process.env.AUDIT_DATA_DIR || path.join(__dirname,'runtime'));
const mailWorker=notificationWorker(dataDir);
const auditUsersPath=path.join(dataDir,'audit-users.json');
const dbPath=path.join(dataDir,'audit-context.json');
const auditUploadDir=path.join(dataDir,'uploads');
const authSecret=process.env.AUDIT_SESSION_SECRET;
if(!authSecret||authSecret.length<32)throw new Error('Set an independent AUDIT_SESSION_SECRET of at least 32 characters.');
const port=Number(process.env.PORT||4188),pythonPath=process.env.PYTHON||'python3';
const authCookieName='audit_session',sessionTtlMs=12*60*60*1000;
const mime={'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.mjs':'text/javascript; charset=utf-8','.json':'application/json; charset=utf-8','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.gif':'image/gif','.svg':'image/svg+xml','.pdf':'application/pdf'};
let queue=Promise.resolve();
const fail=(message,statusCode=400)=>{throw Object.assign(new Error(message),{statusCode});};
async function readJson(file){return JSON.parse(await fs.readFile(file,'utf8'));}
async function atomicJson(file,value){await fs.mkdir(path.dirname(file),{recursive:true,mode:0o700});const tmp=file+'.'+crypto.randomUUID()+'.tmp';await fs.writeFile(tmp,JSON.stringify(value,null,2)+'\n',{mode:0o600});await fs.rename(tmp,file);}
const gzipAsync=promisify(gzip);
async function send(req,res,status,value,type='application/json; charset=utf-8',options={}){
 let bytes=Buffer.isBuffer(value)?value:Buffer.from(typeof value==='string'?value:JSON.stringify(value));
 const cacheable=req.method==='GET'&&status===200&&(options.revalidate||req.url?.includes('/audit-entries?'));
 const headers={'Content-Type':type,'Cache-Control':cacheable?'private, no-cache':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'same-origin','Vary':'Accept-Encoding, Cookie'};
 if(cacheable){headers.ETag='W/"'+crypto.createHash('sha256').update(bytes).digest('hex')+'"';if(req.headers['if-none-match']===headers.ETag){res.writeHead(304,headers);return res.end();}}
 if(bytes.length>1024&&/json|javascript|text\/|svg/.test(type)&&String(req.headers['accept-encoding']||'').split(',').some(v=>{const [name,...params]=v.trim().split(';');return name==='gzip'&&!params.some(p=>/^q=/.test(p.trim())&&Number(p.trim().slice(2))===0);})){bytes=await gzipAsync(bytes);headers['Content-Encoding']='gzip';}
 headers['Content-Length']=bytes.length;res.writeHead(status,headers);res.end(bytes);
}
const forbidden=(req,res,message='Administrator permission required.')=>send(req,res,403,{message});
const badRequest=(req,res,message)=>send(req,res,400,{message});
const notFound=(req,res)=>send(req,res,404,{message:'Not found'});
async function bodyText(req){let size=0,parts=[];for await(const chunk of req){size+=chunk.length;if(size>40*1024*1024)fail('Request exceeds 40 MB.',413);parts.push(chunk);}return Buffer.concat(parts).toString('utf8');}
async function bodyJson(req){try{return JSON.parse(await bodyText(req)||'{}');}catch(e){if(e.statusCode)throw e;fail('Invalid JSON.');}}
function cookieOptions(req,age=sessionTtlMs/1000){return `Path=/; HttpOnly; SameSite=Lax; Max-Age=${age}${req.headers['x-forwarded-proto']==='https'?'; Secure':''}`;}
function signature(value){return crypto.createHmac('sha256',authSecret).update(value).digest('base64url');}
function equal(a,b){const x=Buffer.from(a||''),y=Buffer.from(b||'');return x.length===y.length&&crypto.timingSafeEqual(x,y);}
function userById(userId,directories,admin){if(admin.name===userId)return {...admin,userId,role:'admin'};for(const [projectId,users] of Object.entries(directories)){const user=users.find(u=>u.name===userId&&u.status==='Active'&&u.credential);if(user)return {...user,userId,role:'audit',projectIds:[projectId]};}return null;}
function sessionFor(req,directories,admin){try{const cookie=String(req.headers.cookie||'').split(';').map(x=>x.trim()).find(x=>x.startsWith(authCookieName+'='));if(!cookie)return null;const [payload,sig]=cookie.slice(authCookieName.length+1).split('.');if(!equal(sig,signature(payload)))return null;const token=JSON.parse(Buffer.from(payload,'base64url'));const user=userById(token.userId,directories,admin);if(!user||token.expiresAt<=Date.now()||token.authVersion!==user.credential.salt)return null;return {userId:user.userId,role:user.role,projectIds:user.projectIds,expiresAt:token.expiresAt};}catch{return null;}}

async function asset(req,res,file){try{return send(req,res,200,await fs.readFile(file),mime[path.extname(file)]||'application/octet-stream',{revalidate:true});}catch(e){if(e.code==='ENOENT')return notFound(req,res);throw e;}}
const mobileFiles=new Set(['index.html','app.js','styles.css','core.mjs','manifest.json','sw.js']);
const passwordVerification=passwordChallenges();
let activePdfs=0;
let lastPdf=null;
async function renderPdf(script,payload){
 const cacheKey=crypto.createHash('sha256').update(JSON.stringify([script,payload])).digest('hex');
 if(lastPdf?.key===cacheKey && Date.now()-lastPdf.at<300000)return lastPdf.result;
 if(activePdfs>=2)fail('Two reports are being prepared. Please retry shortly.',429);
 activePdfs++;
 try{return await new Promise((resolve,reject)=>{
 const child=spawn(pythonPath,[script],{env:{...process.env,AUDIT_UPLOAD_ROOT:auditUploadDir,AUDIT_BRAND_ROOT:path.join(dataDir,'branding')},stdio:['pipe','pipe','pipe']}),parts=[];let bytes=0;
 const timer=setTimeout(()=>child.kill(),360000);child.stdout.on('data',part=>{bytes+=part.length;if(bytes>160*1024*1024)child.kill();else parts.push(part);});child.stderr.resume();child.stdin.on('error',()=>{});child.on('error',reject);child.on('close',status=>{clearTimeout(timer);const result={status,stdout:Buffer.concat(parts)};if(status===0)lastPdf={key:cacheKey,at:Date.now(),result};resolve(result);});child.stdin.end(JSON.stringify(payload));
 });}finally{activePdfs--;}
}
async function handle(req,res){
 const url=new URL(req.url,'http://127.0.0.1');
 if(url.pathname==='/healthz')return send(req,res,200,{service:'audit',status:'ok'});
 if(url.pathname.startsWith('/mobile-app/')&&req.method==='GET'){const name=url.pathname.slice(12)||'index.html';if(!mobileFiles.has(name))return notFound(req,res);return asset(req,res,path.join(assetRoot,'mobile/web',name));}
 const [directories,admin,context]=await Promise.all([readJson(auditUsersPath),readJson(path.join(dataDir,'admin-user.json')),readJson(dbPath)]);
 const session=sessionFor(req,directories,admin);
 if(url.pathname==='/logout'){res.setHeader('Set-Cookie',`${authCookieName}=; ${cookieOptions(req,0)}`);res.writeHead(303,{Location:'/login'});return res.end();}
 if(url.pathname==='/forgot-password'){
  if(req.method==='GET')return send(req,res,200,forgotPasswordPage(),'text/html');
  if(req.method!=='POST')return notFound(req,res);
  const form=new URLSearchParams(await bodyText(req));
  const account=String(form.get('account')||'').trim().toLowerCase();
  const candidates=[{...admin,email:process.env.AUDIT_ADMIN_EMAIL||admin.email},...Object.values(directories).flat().filter(u=>u.status==='Active')];
  const matches=candidates.filter(u=>u.name.toLowerCase()===account||String(u.email||'').toLowerCase()===account);
  let id=crypto.randomBytes(32).toString('hex');
  if(matches.length===1&&matches[0].email){
   try{id=await passwordVerification.begin(matches[0],'/app',smtpSend);}catch{}
  }
  res.setHeader('Set-Cookie','audit_password='+id+'; '+cookieOptions(req,600));
  return send(req,res,200,passwordPage('If an active account matches, a verification code has been sent to its registered email. Enter the code and choose a new password.',true),'text/html');
 }
 if(url.pathname==='/login'){
  if(req.method==='GET')return send(req,res,200,loginPage('',url.searchParams.get('next')),'text/html');
  if(req.method!=='POST')return notFound(req,res);
  const form=new URLSearchParams(await bodyText(req));const user=userById(form.get('userid'),directories,admin);
  if(!user||!verifyAuditPassword(form.get('password'),user.credential))return send(req,res,401,loginPage('invalid',form.get('next')),'text/html');
  if(user.role!=='admin' && (!user.emailVerifiedAt || user.mustChangePassword!==false)){
   try{
    const id=await passwordVerification.begin(user,safeAuditReturn(form.get('next')),smtpSend);
    res.setHeader('Set-Cookie',`audit_password=${id}; ${cookieOptions(req,600)}`);
    res.writeHead(303,{Location:'/change-password'});return res.end();
   }catch(error){return send(req,res,503,passwordPage(error.message),'text/html');}
  }
  const payload=Buffer.from(JSON.stringify({userId:user.userId,authVersion:user.credential.salt,expiresAt:Date.now()+sessionTtlMs})).toString('base64url');
  res.setHeader('Set-Cookie',`${authCookieName}=${payload}.${signature(payload)}; ${cookieOptions(req)}`);res.writeHead(303,{Location:safeAuditReturn(form.get('next'))});return res.end();
 }
 if(url.pathname==='/change-password'){
  const id=String(req.headers.cookie||'').split(';').map(v=>v.trim()).find(v=>v.startsWith('audit_password='))?.slice(15);
  const challenge=passwordVerification.get(id);
  if(req.method==='GET'){
   if(!challenge&&!session){res.writeHead(303,{Location:'/login'});return res.end();}
   return send(req,res,200,passwordPage(challenge?'Enter the verification code sent to your registered email and choose a new password.':'Confirm your current password to receive a verification code.',Boolean(challenge)),'text/html');
  }
  if(req.method!=='POST')return notFound(req,res);
  const form=new URLSearchParams(await bodyText(req));
  if(!challenge){
   const user=session&&userById(session.userId,directories,admin);
   if(!user||!verifyAuditPassword(form.get('currentPassword'),user.credential))return send(req,res,400,passwordPage('Current password could not be verified.'),'text/html');
   try{
    const token=await passwordVerification.begin(user,'/app',smtpSend);
    res.setHeader('Set-Cookie',`audit_password=${token}; ${cookieOptions(req,600)}`);res.writeHead(303,{Location:'/change-password'});return res.end();
   }catch(error){return send(req,res,503,passwordPage(error.message),'text/html');}
  }
  const verified=passwordVerification.verify(id,form.get('code'));
  const user=userById(challenge.userId,directories,admin);
  if(!verified||!user||user.email!==challenge.email||user.credential.salt!==challenge.authVersion)return send(req,res,400,passwordPage('Verification failed or expired. Sign in again to request a new code.',true),'text/html');
  const password=form.get('password');
  if(password!==form.get('confirm')||verifyAuditPassword(password,user.credential))return send(req,res,400,passwordPage('Choose a different password and enter the same password in both fields.',true),'text/html');
  let credential;
  try{credential=hashAuditPassword(password);}catch(error){return send(req,res,400,passwordPage(error.message,true),'text/html');}
  if(user.role==='admin'){
   await atomicJson(path.join(dataDir,'admin-user.json'),{...admin,credential,emailVerifiedAt:new Date().toISOString(),mustChangePassword:false});
  }else{
   const account=Object.values(directories).flat().find(u=>u.name===user.name);
   Object.assign(account,{credential,emailVerifiedAt:new Date().toISOString(),mustChangePassword:false});
   await atomicJson(auditUsersPath,directories);
  }
  passwordVerification.remove(id);
  res.setHeader('Set-Cookie',[`audit_password=; ${cookieOptions(req,0)}`,`${authCookieName}=; ${cookieOptions(req,0)}`]);
  return send(req,res,200,passwordPage('Email verified and password updated. Sign in with your new password.'),'text/html');
 }
 if(!session){if(url.pathname.startsWith('/api/'))return send(req,res,401,{message:'Authentication required'});res.writeHead(303,{Location:'/login?next='+encodeURIComponent(safeAuditReturn(url.pathname+url.search))});return res.end();}
 if(url.pathname==='/api/session')return send(req,res,200,session);
 if(['/','/app','/audit'].includes(url.pathname)&&req.method==='GET')return asset(req,res,path.join(__dirname,'index.html'));
 if(url.pathname==='/audit/text-format.mjs' && req.method==='GET')return asset(req,res,path.join(assetRoot,'audit/text-format.mjs'));
 if(['/app.js','/styles.css'].includes(url.pathname)&&req.method==='GET')return asset(req,res,path.join(__dirname,url.pathname.slice(1)));
 if(/^\/public\/[a-zA-Z0-9_.-]+\.(png|jpe?g|webp|svg)$/.test(url.pathname))return asset(req,res,existsSync(path.join(dataDir,'branding',path.basename(url.pathname)))?path.join(dataDir,'branding',path.basename(url.pathname)):path.join(assetRoot,url.pathname));
 const projectId=context.project.id;
 if(session.role!=='admin'&&!session.projectIds?.includes(projectId))return forbidden(req,res,'Audit project access required.'); const auditActor={...auditIdentity(session,directories[projectId]||[]),timeZone:workflowOptions.timeZone};
 auditActor.reopenActions=canReopenActions(auditActor);
 if(auditActor.admin)auditActor.email=process.env.AUDIT_ADMIN_EMAIL || admin.email || '';
 const issueScope=assignedIssueScope(auditActor);
 const visibleIssue=entry=>auditUserInCompany(auditActor,entry.entity||context.company.name)&&canViewIssue(auditActor,entry);
 const allowedCompanies=auditCompanies(context).filter(name=>auditUserInCompany(auditActor,name));
 const requireCompany=name=>{const company=selectedCompany(context,name || allowedCompanies[0]);if(!auditUserInCompany(auditActor,company))fail('You do not have access to this company.',403);return company;};
 const assignmentOptions=entry=>({...workflowOptions,company:entry?.entity || context.company.name});
 const visibleAssignees=users=>auditAssignees(users,[admin.name]).filter(user=>auditActor.admin || allowedCompanies.some(company=>auditUserInCompany(user,company)));
 const visibleContext=value=>{
  const settings=value.project.settings||{},companies=auditCompanies(value).filter(name=>auditUserInCompany(auditActor,name)),profiles=companyProfiles(value),profile=profiles[companies[0]];
  return {company:{name:companies[0]||''},project:{id:projectId,name:profile?.projectName||'',settings:{auditSetup:profile?.auditSetup,auditReport:profile?.auditReport,brandingLogoUrl:settings.brandingLogoUrl,auditCompanies:companies,auditCompanyProfiles:Object.fromEntries(Object.entries(profiles).filter(([name])=>companies.includes(name))),auditSourceReports:Object.fromEntries(Object.entries(settings.auditSourceReports||{}).filter(([,r])=>companies.includes(r.companyName))),auditReportsByYear:profile?.auditReportsByYear}}};
 };
 const verifyImageReferences=async entry=>{
  if(!issueScope && (auditActor.admin || auditActor.companyScope!=='selected'))return;
  const refs=e=>[e.photoUrl,...(e.observationImages||[]).map(i=>i.url),...(e.actions||[]).flatMap(a=>(a.responses||[]).flatMap(r=>(r.images||[]).map(i=>i.url)))].filter(Boolean);
  const rows=await allAuditEntries(dbPath,projectId),allowed=new Set(rows.filter(visibleIssue).flatMap(refs));
  if(refs(entry).some(url=>!allowed.has(url)))fail('Evidence must belong to a company you can access, or be uploaded as a new image.',403);
 };


 if(url.pathname.startsWith('/audit/uploads/')){
  const prefix='/audit/uploads/'+safeFileSegment(projectId)+'/';
  if(!url.pathname.startsWith(prefix)||!/^[-a-zA-Z0-9_./]+$/.test(url.pathname)||url.pathname.includes('..'))return forbidden(req,res);
  if(issueScope || (auditActor.companyScope==='selected' && !auditActor.admin)){const rows=await allAuditEntries(dbPath,projectId);const referenced=e=>e.photoUrl===url.pathname || (e.observationImages||[]).some(i=>i.url===url.pathname) || (e.actions||[]).some(a=>(a.responses||[]).some(r=>(r.images||[]).some(i=>i.url===url.pathname)));if(!rows.some(e=>visibleIssue(e)&&referenced(e)))return forbidden(req,res,'Company access required.');}
  return asset(req,res,path.join(auditUploadDir,url.pathname.slice('/audit/uploads/'.length)));
 }
 if(/^\/audit\/evidence\/[-a-zA-Z0-9_]+\.(png|jpe?g|webp)$/.test(url.pathname)){
  const entries=await allAuditEntries(dbPath,projectId);
  if(!entries.some(e=>visibleIssue(e)&&(e.photoUrl===url.pathname||e.observationImages?.some(i=>i.url===url.pathname))))return forbidden(req,res);
  return asset(req,res,path.join(assetRoot,url.pathname));
 }
 const match=url.pathname.match(/^\/api\/projects\/([^/]+)\/(audit-context|audit-access|audit-entries|audit-sync|audit-settings|audit-branding|audit-pdf|audit-source-report|audit-source-import)$/);
 if(!match||match[1]!==projectId)return notFound(req,res);
 const child=match[2],payload=context;

 if(child==='audit-entries' && url.searchParams.get('notifications')==='status' && req.method==='GET'){if(!auditActor.admin)return forbidden(req,res);return send(req,res,200,mailWorker.status());}
 if(child==='audit-branding'){
  if(!auditActor.admin)return forbidden(req,res);
  if(req.method!=='PUT')return notFound(req,res);
  const patch=await bodyJson(req);const match=String(patch.dataUrl||'').match(/^data:image\/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$/);
  if(!match)fail('Choose a PNG, JPG or WebP logo.');
  const buffer=Buffer.from(match[2],'base64');if(buffer.length>3*1024*1024||buffer.length<12)fail('Logo must be smaller than 3 MB.');
  const valid=match[1]==='png'?buffer.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])):match[1]==='jpeg'?buffer[0]===255&&buffer[1]===216:buffer.subarray(0,4).toString()==='RIFF'&&buffer.subarray(8,12).toString()==='WEBP';
  if(!valid)fail('Invalid image format.');
  await fs.mkdir(path.join(dataDir,'branding'),{recursive:true,mode:0o700});const name='audit-brand-logo.'+match[1];await fs.writeFile(path.join(dataDir,'branding',name),buffer,{mode:0o600});
  context.project.settings||={};context.project.settings.brandingLogoUrl='/public/'+name+'?v='+Date.now();await atomicJson(dbPath,context);return send(req,res,200,context);
 }
 if(child==='audit-settings'){
  if(!auditActor.companySetup)return forbidden(req,res,'Company setup permission required.');
  if(req.method!=='PUT')return notFound(req,res);
  const patch=await bodyJson(req);if(patch.companyProfile){
   if(patch.newCompany){if(!auditActor.admin&&auditActor.companyScope==='selected')return forbidden(req,res,'All-company access is required to add a company.');}
   else requireCompany(patch.companyProfile.name);
   const updated=saveCompanyProfile(context,patch);await atomicJson(dbPath,updated);return send(req,res,200,auditActor.admin?updated:visibleContext(updated));
  }
  if(!auditActor.admin)return forbidden(req,res,'Use the company setup form.');
  if(context.project.settings?.auditCompanyProfiles)fail('Use the company-specific settings form. Refresh the webapp.');
  if(!String(patch.companyName||'').trim()||!String(patch.projectName||'').trim())fail('Company and project names are required.');
  if(!patch.auditSetup||['years','departments','areas'].some(key=>!Array.isArray(patch.auditSetup[key])||!patch.auditSetup[key].length||patch.auditSetup[key].some(v=>typeof v!=='string'||!v.trim())))fail('Provide report years, departments and audit areas.');
  if(patch.auditSetup.years.some(year=>!/^\d{4}$/.test(year)))fail('Report years must have four digits.');
  if(patch.auditCompanies!==undefined){if(!Array.isArray(patch.auditCompanies)||!patch.auditCompanies.length||patch.auditCompanies.some(c=>typeof c!=='string'||!c.trim()||c.length>200))fail('Provide company names, one per line.');const used=await allAuditEntries(dbPath,projectId);const allowed=new Set([patch.companyName.trim(),...patch.auditCompanies.map(c=>c.trim())]);if(used.some(e=>e.entity&&!allowed.has(e.entity)))fail('A company with existing findings cannot be removed.');}
  context.company.name=patch.companyName.trim();context.project.name=patch.projectName.trim();context.project.settings={...context.project.settings,auditSetup:patch.auditSetup,auditReport:patch.auditReport||{},auditCompanies:patch.auditCompanies||auditCompanies(context)};
  await atomicJson(dbPath,context);return send(req,res,200,context);
 }
 if(child==='audit-source-import'){
  if(!auditActor.admin)return forbidden(req,res);
  if(req.method!=='POST')return notFound(req,res);
  const patch=await bodyJson(req);if(!/^oban-report-import-[a-zA-Z0-9-]+$/.test(patch.packageName||''))return badRequest(req,res,'Invalid staged report package.');
  return send(req,res,200,await importSourceReports(dataDir,path.join(path.dirname(dataDir),'releases',patch.packageName)));
 }
 if(child==='audit-source-report'){
  if(issueScope)return forbidden(req,res,'Full source reports are unavailable. Download your assigned issues instead.');
  if(req.method!=='GET')return notFound(req,res);
  const year=url.searchParams.get('auditYear'),company=requireCompany(url.searchParams.get('company'));
  const report=context.project.settings?.auditSourceReports?.[year];
  if(!/^\d{4}$/.test(year||'')||!report||report.companyName!==company)return notFound(req,res);
  const file=path.join(dataDir,'reports',year,'original.pdf');const bytes=await fs.readFile(file);
  if(crypto.createHash('sha256').update(bytes).digest('hex')!==report.sha256)throw new Error('Source report integrity check failed.');
  res.setHeader('Content-Disposition',`inline; filename="oban-${year}-source.pdf"`);return send(req,res,200,bytes,'application/pdf');
 }
 if(child==='audit-pdf'){
  if(req.method!=='POST')return notFound(req,res);
  const patch=await bodyJson(req),year=String(patch.auditYear||'');
  if(!/^\d{4}$/.test(year))return badRequest(req,res,'Choose a four-digit report year.');
  if(patch.reportMode&&!['draft','final'].includes(patch.reportMode))return badRequest(req,res,'Choose Draft or Finalised report.');
  const company=requireCompany(patch.auditEntity||patch.company);
  const draftReport=patch.reportMode==='draft';
  const entries=companyEntries(await allAuditEntries(dbPath,projectId,year),context,company).filter(visibleIssue).filter(e=>draftReport ? e.status==='Draft' : e.status!=='Draft');
  if(!entries.length)return badRequest(req,res,'No findings for this company and report year.');
  const report=context.project.settings?.auditSourceReports?.[year];
  const imported=!issueScope && !draftReport && report?.companyName===company;
  const reportSettings=companyReportSettings(context,company,year);
  const script=path.join(__dirname,'render_source_report.py');
  const result=await renderPdf(script,{entries,reportSettings,reportYear:year,draftReport,auditEntity:company,sourceReport:imported?report:null,sourceDirectory:imported?path.join(dataDir,'reports',year):null,brandingLogoUrl:context.project.settings?.brandingLogoUrl});
  if(result.status!==0)throw new Error('Audit PDF could not be generated. Check report data and server PDF dependencies.');
  res.setHeader('Content-Disposition',`attachment; filename="audit-${draftReport?'draft-':''}report-${year.replace(/[^0-9]/g,'')||'all'}.pdf"`);return send(req,res,200,result.stdout,'application/pdf');
 }
   let auditDirectories = directories;
  const auditUsers = auditDirectories[projectId] || [];

  if (child === "audit-context" && req.method === "GET") {
    return send(req,res,200,visibleContext(context),"application/json; charset=utf-8",{cacheControl:"no-store"});
  }
  if (child === "audit-access") {
    if (!auditActor.userId) return forbidden(req, res);
    if (req.method === "GET") return send(req, res, 200, {users: auditActor.manageUsers ? auditUsers.map(({credential, ...user}) => user) : [], identity: auditActor, notifications: mailWorker.status(), assignees: visibleAssignees(auditUsers)}, "application/json; charset=utf-8", {cacheControl: "no-store"});
    if (req.method !== "PUT") return notFound(req, res);
    if (!auditActor.manageUsers || (!auditActor.admin && auditActor.companyScope==='selected')) return forbidden(req, res, "User management permission and all-company access required.");
    const patch = await bodyJson(req);
    if (!Array.isArray(patch.users) || new Set(patch.users.map(user => String(user?.name || "").trim())).size !== patch.users.length) return badRequest(req, res, "Provide users with unique sign-in usernames.");
    if (patch.users.some(user => !user || typeof user.name !== "string" || !user.name.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(user.email || ""))) return badRequest(req, res, "A username and valid email are required for each audit user.");
    const administratorName=String(admin.name).toLowerCase();
    if(patch.users.some(user=>user.name.trim().toLowerCase()===administratorName || admin.id && user.id===admin.id))return forbidden(req,res,'Administrator accounts are protected. User managers cannot edit, reset passwords or delete them.');
    const otherUsers = Object.entries(auditDirectories).filter(([id]) => id !== projectId).flatMap(([, users]) => users);
    if(!auditActor.admin && auditUsers.some(u=>u.auditPermissions?.manageUsers && !patch.users.some(v=>v.id===u.id)))return forbidden(req,res,"Only administrators can remove user managers.");
    const users = [];
    for (const user of patch.users) {
      user.name = user.name.trim();
      if ([{userId:admin.name}].some(account => account.userId === user.name) || otherUsers.some(account => account.name === user.name)) return badRequest(req, res, "Audit usernames must be separate from administrator and other project accounts.");
      const existing = auditUsers.find(item => item.id === user.id && item.name === user.name);
      if(!auditActor.admin && Boolean(user.auditPermissions?.manageUsers)!==Boolean(existing?.auditPermissions?.manageUsers))return forbidden(req,res,'Only administrators can grant or revoke user management.');
      const companyScope=user.companyScope ?? existing?.companyScope ?? 'all';
      const companies=companyScope==='selected' ? (user.companies ?? existing?.companies) : [];
      if(!['all','selected'].includes(companyScope) || !Array.isArray(companies) || companyScope==='selected' && (!companies.length || companies.some(name=>!auditCompanies(context).includes(name))))return badRequest(req,res,'Select valid companies or All companies for each user.');
      let credential = existing?.credential;
      try { if (user.password) credential = hashAuditPassword(user.password); }
      catch (error) { return badRequest(req, res, error.message); }
      if (!credential) return badRequest(req, res, "Set a password of at least 12 characters for each new Audit account.");
      users.push({emailVerifiedAt:existing?.email===String(user.email).trim().toLowerCase()?existing?.emailVerifiedAt:undefined,mustChangePassword:user.password?true:(existing?.mustChangePassword ?? true),companyScope,companies:[...new Set(companies)],id: String(user.id), name: user.name.trim(), email: String(user.email).trim().toLowerCase(), status: user.status === "Active" ? "Active" : "Inactive", credential, auditPermissions: {...(user.auditPermissions?.manageUsers===true?{manageUsers:true}:{}),...((user.auditPermissions?.companySetup ?? existing?.auditPermissions?.companySetup) === true ? {companySetup:true} : {}),create: user.auditPermissions?.create === true, recommend: user.auditPermissions?.recommend === true, respond: user.auditPermissions?.respond === true}});
    }
    auditDirectories[projectId] = users;
    await atomicJson(auditUsersPath,auditDirectories);

    return send(req, res, 200, {users: users.map(({credential, ...user}) => user), identity: {...auditIdentity(session, users),email:auditActor.email,timeZone:workflowOptions.timeZone}, assignees: visibleAssignees(users)});
  }
  if (child === "audit-sync" && req.method === "POST") {
    try {
      const request = await bodyJson(req);
      const existing = (await allAuditEntries(dbPath, projectId)).find(entry => entry.id === request.patch?.id);
      requireCompany(existing?.entity || request.patch.entity);
      if(existing&&!visibleIssue(existing))return forbidden(req,res,'This issue is not assigned to you.');
      if(existing?.sourceReport&&request.patch.operation==='update-finding')return forbidden(req,res,'Issued report observations are preserved. Add a new finding or corrective action instead.');
      if(request.patch.operation==='update-action'&&applyDeadlineStatus(existing||{}).actions?.some(a=>a.id===request.patch.actionId&&a.status==='Closed'))return forbidden(req,res,'Only Milo can reopen a closed action. Use the web reopening form.');
      preserveActionHistory(request.patch,existing);
      const prepared = prepareMobileWrite(auditActor, request, existing, {...workflowOptions,timeZone:entryTimeZone(existing)});
      assertNoImplicitReopen(auditActor,existing,prepared.entry);
      if(!existing){prepared.entry.entity=requireCompany(request.patch.entity);delete prepared.entry.sourceReport;}
      requireCompany(prepared.entry.entity || context.company.name);
      if (prepared.duplicate) return send(req,res,200,{entry:prepared.entry,duplicate:true},"application/json; charset=utf-8",{cacheControl:"no-store"});
      validateAuditAssignees(request.patch, auditUsers, [admin.name], assignmentOptions(prepared.entry));
      if(existing?.status==='Draft')validateAuditAssignees({...prepared.entry,operation:undefined},auditUsers,[admin.name],assignmentOptions(prepared.entry));
      if(!existing || existing.status==='Draft' || request.patch.operation==='update-finding')validateCompanyFields(context,prepared.entry);
      await verifyImageReferences(prepared.entry);
      const persisted = await persistAuditEntryImages(projectId, enrollNotifications(applyDeadlineStatus(prepared.entry),existing,auditActor));
      const result = await createAuditEntry(dbPath,projectId,persisted);
      setImmediate(()=>mailWorker.run());
      return send(req,res,200,result,"application/json; charset=utf-8",{cacheControl:"no-store"});
    } catch(error) {
      if ([400,403,404,409].includes(error.statusCode)) return send(req,res,error.statusCode,{message:error.message},"application/json; charset=utf-8",{cacheControl:"no-store"});
      throw error;
    }
  }
  if (child === "audit-entries") {
    if (!session) return forbidden(req, res, "Audit access requires a signed-in user.");
    if (req.method === "GET") {
      url.searchParams.set('company',requireCompany(url.searchParams.get('company')));
      const listing=await indexedReportListing(dataDir,context,url.searchParams,issueScope);
      const items=await Promise.all(listing.items.map(async entry=>({...entry,timeZone:entryTimeZone(entry),actions:await Promise.all((entry.actions||[]).map(async action=>({...action,responseDraft:(auditActor.admin||(auditActor.respond&&auditActor.email===String(action.email||'').toLowerCase()))?await loadResponseDraft(dataDir,projectId,entry.id,action.id,auditActor.userId):null})))})));
      return send(req,res,200,{...listing,items});
    }
    if (req.method === "DELETE") {
      const patch = await bodyJson(req);
      if(typeof patch.id !== 'string' || !patch.id.trim())return badRequest(req,res,'Select a saved draft to delete.');
      const file=path.join(dataDir,'audit-entries.json');
      const entries=await readJson(file);
      const existing=entries.find(entry=>entry.projectId===projectId && entry.id===patch.id);
      if(existing)requireCompany(existing.entity || context.company.name);
      authorizeDraftDeletion(auditActor,existing,patch.baseUpdatedAt);
      // Keep a private recovery copy and media; never delete potentially shared photos.
      await atomicJson(path.join(dataDir,'deleted-drafts',crypto.randomUUID()+'.json'),{deletedAt:new Date().toISOString(),deletedBy:auditActor.userId,entry:existing});
      await atomicJson(file,entries.filter(entry=>entry!==existing));
      return send(req,res,200,{deleted:true,id:existing.id});
    }
    if (req.method === "POST") {
      try {
        const patch = await bodyJson(req);
        const existing = (await allAuditEntries(dbPath, projectId)).find(entry => entry.id === patch.id);
        if(patch.operation==='reopen-action'){
          if(!existing)return notFound(req,res);
          requireCompany(existing.entity);
          if(!visibleIssue(existing))return forbidden(req,res);
          const reopened=reopenAction(auditActor,patch,existing,auditUsers,[admin.name]);
          const result=await createAuditEntry(dbPath,projectId,enrollNotifications(reopened,existing,auditActor));
          setImmediate(()=>mailWorker.run());
          return send(req,res,201,result);
        }
        if(['save-reply-draft','submit-reply'].includes(patch.operation)){
          if(!existing)return notFound(req,res);
          requireCompany(existing.entity);
          if(!visibleIssue(existing))return forbidden(req,res,'This issue is not assigned to you.');
          const stored=await loadResponseDraft(dataDir,projectId,existing.id,patch.actionId,auditActor.userId);
          const prepared=prepareResponse(auditActor,patch,existing,stored,{...workflowOptions,timeZone:entryTimeZone(existing)});
          if(prepared.draft){
            await writeResponseDraft(dataDir,projectId,existing.id,patch.actionId,auditActor.userId,prepared.draft);
            return send(req,res,200,{draft:prepared.draft});
          }
          const persisted=await persistAuditEntryImages(projectId,enrollNotifications(applyDeadlineStatus(prepared.entry),existing,auditActor));
          const result=await createAuditEntry(dbPath,projectId,persisted);
          await removeResponseDraft(dataDir,projectId,existing.id,patch.actionId,auditActor.userId);
          return send(req,res,201,result);
        }
        if(patch.operation==='save-draft' && !existing)fail('Draft not found. It may have been deleted.',404);
        requireCompany(existing?.entity || patch.entity);
        if(existing&&!visibleIssue(existing))return forbidden(req,res,'This issue is not assigned to you.');
        if(!existing || existing.status==='Draft'){patch.entity=requireCompany(patch.entity || existing?.entity);delete patch.sourceReport;}
        preserveActionHistory(patch,existing);
        if(patch.operation==='update-action'){
          const action=applyDeadlineStatus(existing||{}).actions?.find(a=>a.id===patch.actionId);
          if(action?.status==='Closed')return forbidden(req,res,'Only Milo can reopen a closed action. Use Reopen / reassign with a new due date and reason.');
        }
        validateAuditAssignees(patch, auditUsers, [admin.name], assignmentOptions(existing?.status==='Draft' ? patch : existing || patch));
        const authorized = applyAuditWrite(auditActor, patch, existing, {...workflowOptions,timeZone:entryTimeZone(existing)});
        assertNoImplicitReopen(auditActor,existing,authorized);
        if(existing?.status==='Draft')validateAuditAssignees({...authorized,operation:undefined},auditUsers,[admin.name],assignmentOptions(authorized));
        if(!existing || existing.status==='Draft')validateCompanyFields(context,authorized);
        await verifyImageReferences(authorized);
        const persistedPatch = await persistAuditEntryImages(projectId, enrollNotifications(applyDeadlineStatus(authorized),existing,auditActor));
        const result = await createAuditEntry(dbPath, projectId, persistedPatch);
        setImmediate(()=>mailWorker.run());
        return send(req, res, 201, result, "application/json; charset=utf-8", { cacheControl: "no-store" });
      } catch (error) {
        if ([400, 403, 404, 409].includes(error.statusCode)) return send(req, res, error.statusCode, {message: error.message});
        throw error;
      }
    }
    return notFound(req, res);
  }

 return notFound(req,res);
}
function safeFileSegment(value, fallback = "item") {
  return String(value || fallback)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 72) || fallback;
}
function imageExtension(mimeType = "") {
  const type = String(mimeType).toLowerCase();
  if (type === "image/png") return "png";
  if (type === "image/webp") return "webp";
  if (type === "image/gif") return "gif";
  return "jpg";
}
async function saveAuditDataUrlImage(dataUrl, projectId, auditYear, name = "audit-image") {
  const match = String(dataUrl || "").match(/^data:(image\/(?:png|jpe?g|webp|gif));base64,([a-z0-9+/=\s]+)$/i);
  if (!match) return "";
  const buffer = Buffer.from(match[2].replace(/\s+/g, ""), "base64");
  if (!buffer.length) return "";
  const yearSegment = safeFileSegment(auditYear || "undated", "undated");
  const projectSegment = safeFileSegment(projectId || "project", "project");
  const hash = crypto.createHash("sha256").update(buffer).digest("hex").slice(0, 16);
  const nameSegment = safeFileSegment(path.parse(name || "audit-image").name, "audit-image");
  const ext = imageExtension(match[1]);
  const fileName = `${Date.now()}-${hash}-${nameSegment}.${ext}`;
  const relativeUrl = `/audit/uploads/${projectSegment}/${yearSegment}/${fileName}`;
  const absolute = path.join(auditUploadDir, relativeUrl.slice("/audit/uploads/".length));
  if (!absolute.startsWith(auditUploadDir)) throw new Error("Audit upload path is invalid");
  await fs.mkdir(path.dirname(absolute), { recursive: true });
  await fs.writeFile(absolute, buffer);
  return relativeUrl;
}
async function persistAuditEntryImages(projectId, entry = {}) {
  const auditYear = entry.auditYear || "";
  const next = { ...entry };
  if (typeof next.photoDataUrl === "string" && next.photoDataUrl.startsWith("data:image/")) {
    const photoUrl = await saveAuditDataUrlImage(next.photoDataUrl, projectId, auditYear, next.photoName || "field-photo");
    if (photoUrl) {
      next.photoUrl = photoUrl;
      delete next.photoDataUrl;
    }
  }
  if (Array.isArray(next.observationImages)) {
    next.observationImages = await Promise.all(next.observationImages.map(async (item, index) => {
      if (!item || typeof item !== "object") return item;
      if (typeof item.dataUrl === "string" && item.dataUrl.startsWith("data:image/")) {
        const url = await saveAuditDataUrlImage(item.dataUrl, projectId, auditYear, item.name || `observation-${index + 1}`);
        return {
          url,
          name: String(item.name || `Observation image ${index + 1}`),
          description: String(item.description || ""),
          descriptionStyles: item.descriptionStyles || [],
        };
      }
      return item;
    }));
  }
  if(Array.isArray(next.actions))next.actions=await Promise.all(next.actions.map(async action=>({...action,responses:await Promise.all((action.responses||[]).map(async reply=>({...reply,images:await Promise.all((reply.images||[]).map(async image=>{
    if(!image.dataUrl)return image;
    const url=await saveAuditDataUrlImage(image.dataUrl,projectId,auditYear,image.name||'action-update');
    if(!url)fail('Action evidence could not be saved.');
    return {url,name:image.name||'Action evidence',description:image.description||''};
  }))})))})));
  return next;
}
const server=http.createServer((req,res)=>{
 const pending=queue.then(()=>handle(req,res));if(!['GET','HEAD'].includes(req.method)&&!req.url?.split('?')[0].endsWith('/audit-pdf'))queue=pending.catch(()=>{});
 pending.catch(error=>{if(!res.headersSent)send(req,res,error.statusCode||500,{message:error.statusCode?error.message:'Audit service error. Please retry or contact the administrator.'});else res.end();console.error(error.statusCode||500,error.message);});
});
if(existsSync(path.join(dataDir,'report-import.pending.json')))throw new Error('Incomplete report import; restore its private backup before starting.');
await Promise.all(['audit-context.json','audit-users.json','audit-entries.json','admin-user.json'].map(file=>readJson(path.join(dataDir,file))));
await refreshDeadlineStatuses();
server.listen(port,'127.0.0.1',()=>console.log(`Standalone Audit listening on 127.0.0.1:${port}`));

async function refreshDeadlineStatuses(){
 const file=path.join(dataDir,'audit-entries.json');
 const entries=await readJson(file),now=new Date();
 const updated=entries.map(entry=>applyDeadlineStatus(entry,now));
 if(updated.some((entry,i)=>entry!==entries[i]))await atomicJson(file,updated);
}
setInterval(()=>{
 const pending=queue.then(refreshDeadlineStatuses);
 queue=pending.catch(error=>console.error('Deadline status update failed:',error.message));
 pending.then(()=>mailWorker.run()).catch(()=>{});
},60000).unref();
setImmediate(()=>mailWorker.run());

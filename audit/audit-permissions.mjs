import {normalizeTextStyles} from './text-format.mjs';
import { randomUUID, randomBytes, scryptSync, timingSafeEqual } from "node:crypto";
export function auditIdentity(session, users = []) {
  const user = users.find(user => user.name === session?.userId);
  const admin = session?.role === "admin";
  const active = user && user.status === "Active";
  return { companyScope: user?.companyScope === "selected" ? "selected" : "all", companies: Array.isArray(user?.companies) ? user.companies : [], userId: session?.userId || "", email: active ? String(user.email || "").toLowerCase() : "", admin,
    create: admin || Boolean(active && user.auditPermissions?.create),
    manageUsers: admin || Boolean(active && user.auditPermissions?.manageUsers),
    companySetup: admin || Boolean(active && user.auditPermissions?.companySetup),
    recommend: admin || Boolean(active && user.auditPermissions?.recommend),
    respond: admin || Boolean(active && user.auditPermissions?.respond) };
}
function reject(message, statusCode = 403) { throw Object.assign(new Error(message), {statusCode}); }
function validDate(value) { return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value; }
function validateOwnerEmail(entry) {
  if (entry.ownerEmail && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(entry.ownerEmail).trim())) reject('Enter a valid responsible owner email before finalizing.',400);
  if (entry.owner2Email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(entry.owner2Email).trim())) reject('Enter a valid owner 2 email before finalizing.',400);
}
export function validateAction(action) {
  if (!action || !String(action.description || "").trim() || !String(action.owner || "").trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(action.email || "") || !validDate(action.dueDate)) reject("Each action requires a description, responsible person, valid email and due date.", 400);
  if (action.responseDueDate && !validDate(action.responseDueDate)) reject("Invalid follow-up due date.", 400);
}
export function actionsFor(entry) {
  if (entry.sourceReport) return entry.actions || [];
  if (entry.actions?.length) return entry.actions;
  if (!entry.recommendation || entry.recommendation === "Corrective action pending assignment.") return [];
  return [{id: "legacy", description: entry.recommendation, owner: entry.owner || "", email: "", dueDate: entry.dueDate || "", status: entry.status || "Open", responses: []}];
}
function responseImages(images=[]){
  if(!Array.isArray(images)||images.length>8)reject('An action update supports up to 8 photos.',400);
  return images.map(image=>{
    if(!image||typeof image.dataUrl!=='string'||!/^data:image\/(?:png|jpeg|webp);base64,[a-z0-9+/=]+$/i.test(image.dataUrl)||image.dataUrl.length>4*1024*1024)reject('Use JPEG, PNG or WebP photos up to 3 MB each.',400);
    return {dataUrl:image.dataUrl,name:String(image.name||'Action evidence').slice(0,200),description:String(image.description||'').slice(0,2000)};
  });
}
export function auditToday(now = new Date(), timeZone = 'Asia/Kuala_Lumpur') {
  return new Intl.DateTimeFormat('en-CA', {timeZone, year:'numeric', month:'2-digit', day:'2-digit'}).format(now);
}
export function actionLocked(action, options = {}) {
  return validDate(action.dueDate) && action.dueDate < auditToday(options.now || new Date(), options.timeZone);
}
export function authorizeDraftDeletion(identity, existing, baseUpdatedAt) {
  if (!identity.userId) reject('Sign in to delete a draft.',401);
  if (!existing) reject('Draft not found.',404);
  if (!identity.admin && (!identity.create || existing.createdBy !== identity.userId)) reject('Only the draft creator or administrator can delete this draft.');
  if (existing.status !== 'Draft' || existing.sourceReport) reject('Only drafts can be deleted. Finalized items are locked.',409);
  if (!baseUpdatedAt || baseUpdatedAt !== existing.updatedAt) reject('This draft changed. Reopen it before deleting.',409);
}
export function assertFinalizedAuditWrite(identity, patch, existing, options = {}) {
  if (options.lockFinalized && existing && existing.status !== 'Draft' && !identity.admin && patch.operation !== 'reply') {
    reject('This audit item is finalized. Only the assigned respondent can record corrective actions; ask an administrator to change the finding or recommendation.');
  }
}
export function validateFindingMetadata(patch) {
  if ('findingTitle' in patch && (typeof patch.findingTitle!=='string' || patch.findingTitle.length>500)) reject('Finding title must be text of up to 500 characters.',400);
  if ('findingType' in patch && !['Issue','Good point'].includes(patch.findingType)) reject('Choose Issues or Good point for the finding type.',400);
  if ('repeatIssue' in patch && typeof patch.repeatIssue!=='boolean') reject('Choose Yes or No for repeat issue.',400);
  if ('previousYearFinding' in patch && (typeof patch.previousYearFinding!=='string' || patch.previousYearFinding.length>20000)) reject('Previous audit notes must be text of up to 20,000 characters.',400);
}
export function applyAuditWrite(identity, patch, existing, options = {}) {
  if (!identity.userId) reject("Sign in to update audits.");
  assertFinalizedAuditWrite(identity, patch, existing, options);
  if (!patch.operation || patch.operation==='save-draft') validateFindingMetadata(patch);
  const now = (options.now || new Date()).toISOString();
  if (options.drafts && patch.operation === 'reopen-draft') {
    if (!identity.admin) reject('Only administrators can reopen finalized audit items.');
    if (!existing) reject('Finding not found.',404);
    if (existing.sourceReport) reject('Imported report findings remain locked.',409);
    if (existing.status === 'Draft') reject('This item is already a draft.',409);
    if (!patch.baseUpdatedAt || patch.baseUpdatedAt !== existing.updatedAt) reject('This item changed. Refresh before reopening.',409);
    return {...existing,status:'Draft',reopenedAt:now,reopenedBy:identity.userId,updatedAt:now};
  }
  if (options.drafts && (patch.status === 'Draft' && !existing || existing?.status === 'Draft')) {
    if (existing?.sourceReport) reject('Issued reports cannot become drafts.');
    if (!identity.create || existing && !identity.admin && existing.createdBy !== identity.userId) reject('Only the draft creator or administrator can edit this draft.');
    if (patch.operation && patch.operation !== 'save-draft') reject('Edit and finalize this draft before updating actions.',400);
    if (existing && patch.baseUpdatedAt !== existing.updatedAt) reject('This draft changed. Reopen it before saving.',409);
    const status = patch.status || 'Draft';
    if (!['Draft','Open'].includes(status)) reject('Select Open to finalize a draft.',400);
    const fields = ['findingTitle','findingType','repeatIssue','previousYearFinding','finding','findingStyles','impact','impactStyles','department','area','priority','location','reference','auditYear','owner','ownerEmail','owner2','owner2Email','dueDate','entity','photoDataUrl','photoUrl','photoName','geo','observationImages'];
    const next = {...existing,...Object.fromEntries(fields.filter(k=>k in patch).map(k=>[k,patch[k]])),id:existing?.id || patch.id,status,createdBy:existing?.createdBy || identity.userId,capturedAt:existing?.capturedAt || now,updatedAt:now};
    for(const field of ['finding','impact'])if(field in patch && patch[field]!==existing?.[field] && !(field+'Styles' in patch))next[field+'Styles']=[];
    const actions = patch.actions || existing?.actions || [];
    if (!Array.isArray(actions) || actions.some(a=>!a || typeof a!=='object')) reject('Invalid corrective actions.',400);
    if (actions.some(a=>a.description || a.owner || a.email || a.dueDate) && !identity.recommend) reject('Corrective action permission is required.');
    if (existing?.reopenedAt && existing.actions?.some(a=>a.responses?.length && !actions.some(b=>b.id===a.id))) reject('Recommendations with corrective-action history cannot be removed.',400);
    const ids=actions.map(a=>a.id).filter(Boolean);
    if(new Set(ids).size!==ids.length)reject('Recommendation identifiers must be unique.',400);
    next.actions = actions.map(a=>{
      const prior=existing?.reopenedAt ? existing.actions?.find(old=>old.id===a.id) : null;
      return {id:a.id || randomUUID(),description:String(a.description||''),descriptionStyles:normalizeTextStyles(a.description,a.descriptionStyles),owner:String(a.owner||''),email:String(a.email||''),dueDate:String(a.dueDate||''),status:'Open',responses:prior?.responses || [],responseDueDate:prior?.responseDueDate || ''};
    });
    next.recommendation=next.actions.map(a=>a.description).join('\n\n');
    if (status === 'Open') {
      validateOwnerEmail(next);
      if (!String(next.finding || '').trim()) reject('Observation / Finding is required before finalizing.',400);
      next.actions.forEach(validateAction);
    }
    return next;
  }
  if (options.drafts && patch.operation === 'update-action' && !identity.admin) {
    const action=actionsFor(existing || {}).find(a=>a.id===patch.actionId);
    if (action && actionLocked(action,options)) reject('The deadline has passed. Ask an administrator to extend it.');
  }
  if (patch.operation === "reply") {
    if (!existing) reject("Finding not found.", 404);
    const actions = actionsFor(existing);
    const action = actions.find(action => action.id === patch.actionId);
    if (!action) reject("Action not found.", 404);
    if (!identity.admin && (!identity.respond || !identity.email || identity.email !== String(action.email).toLowerCase())) reject("Only the assigned respondent can reply to this action.");
    if (options.drafts && !identity.admin && actionLocked(action,options)) reject('The due date has passed. Updates are locked; ask an administrator to extend the deadline.');
    if (!String(patch.text || "").trim()) reject("Response is required.", 400);
    if (patch.dueDate && !validDate(patch.dueDate)) reject("Invalid follow-up due date.", 400);
    if (!["Open", "In progress", "Closed"].includes(patch.status)) reject("Invalid action status.", 400);
    const updated = actions.map(item => item.id !== action.id ? item : {...item, status: patch.status, responseDueDate: patch.dueDate || "", responses: [...(item.responses || []), {id: randomUUID(), text: patch.text.trim(), textStyles: normalizeTextStyles(patch.text.trim(),patch.textStyles), author: identity.userId, email: identity.email, dueDate: patch.dueDate || "", createdAt: now, status: patch.status, images: responseImages(patch.images)}]});
    return {...existing, actions: updated, status: updated.every(action => action.status === "Closed") ? "Closed" : updated.some(action => action.status !== "Open") ? "In progress" : "Open", updatedAt: now};
  }
  if (patch.operation === "update-action") {
    if (!identity.recommend) reject("Corrective action permission is required.");
    if (!existing) reject("Finding not found.", 404);
    validateAction(patch.action);
    const actions = actionsFor(existing);
    if (!actions.some(action => action.id === patch.actionId)) reject("Action not found.", 404);
    const updated = actions.map(action => action.id !== patch.actionId ? action : {...action, description: patch.action.description, descriptionStyles: normalizeTextStyles(patch.action.description,patch.action.descriptionStyles), owner: patch.action.owner, email: patch.action.email, dueDate: patch.action.dueDate});
    return {...existing, actions: updated, recommendation: updated.map(action => action.description).join("\n\n"), updatedAt: now};
  }
  if (patch.operation === "add-action") {
    if (!identity.recommend) reject("Corrective action permission is required.");
    if (!existing) reject("Finding not found.", 404);
    validateAction(patch.action);
    const action = {...patch.action, id: randomUUID(), status: "Open", responses: []};
    const actions = [...actionsFor(existing), action];
    return {...existing, actions, recommendation: actions.map(action => action.description).join("\n\n"), status: "Open", updatedAt: now};
  }
  if (existing) reject("Use the action or response controls to update this finding.");
  if (!identity.create) reject("Audit creator permission is required.");
  if ((patch.actions?.length || patch.recommendation && patch.recommendation !== "Corrective action pending assignment.") && !identity.recommend) reject("Corrective action permission is required.");
  validateOwnerEmail(patch);
  const actions = (patch.actions || []).map(action => { validateAction(action); return {...action, id: randomUUID(), responses: [], status: "Open"}; });
  return {...patch, actions, projectId: undefined, status: "Open", createdBy: identity.userId, capturedAt: now, updatedAt: now};
}

export function hashAuditPassword(password) {
  if (typeof password !== "string" || password.length < 12 || password.length > 256) reject("Audit passwords must contain 12–256 characters.", 400);
  const salt = randomBytes(16).toString("hex");
  return {salt, hash: scryptSync(password, salt, 64).toString("hex")};
}
export function verifyAuditPassword(password, credential) {
  if (typeof password !== "string" || password.length > 256 || !credential?.salt || !credential?.hash) return false;
  const expected = Buffer.from(credential.hash, "hex");
  const actual = scryptSync(password, credential.salt, 64);
  return expected.length === actual.length && timingSafeEqual(expected, actual);
}
export function auditApiAllowed(session, pathname, method) {
  if (session?.role !== "audit") return true;
  if (pathname === "/api/session") return method === "GET";
  const match = pathname.match(/^\/api\/projects\/([^/]+)\/(audit-context|audit-access|audit-entries|audit-pdf|audit-sync)$/);
  if (!match || !session.projectIds?.includes(match[1])) return false;
  return match[2] === "audit-context" || match[2] === "audit-access" ? method === "GET" : match[2] === "audit-entries" ? ["GET", "POST"].includes(method) : method === "POST";
}

// Assignment options expose only the active Audit directory, never FM2 accounts or credentials.
export function auditUserInCompany(user, company) {
  return user?.admin || user?.companyScope !== 'selected' || Boolean(company && user.companies?.includes(company));
}
export function auditAssignees(users, reservedNames = []) {
  const excluded = new Set(['admin', ...reservedNames].map(name => String(name).toLowerCase()));
  return users.filter(user => user.status === 'Active' && !excluded.has(String(user.name).toLowerCase()))
    .map(({id,name,email,auditPermissions,companyScope,companies}) => ({id,name,email,canRespond:Boolean(auditPermissions?.respond),companyScope:companyScope==='selected'?'selected':'all',companies:Array.isArray(companies)?companies:[]}));
}
export function validateAuditAssignees(patch, users, reservedNames = [], options = {}) {
  if (options.drafts && patch.status === 'Draft' && (!patch.operation || patch.operation === 'save-draft')) return;
  const choices = auditAssignees(users,reservedNames);
  for (const field of ['ownerEmail','owner2Email']) if ((!patch.operation || patch.operation==='save-draft') && patch[field]) {
    const owner=choices.find(u=>u.email.toLowerCase()===String(patch[field]).trim().toLowerCase() && (!options.company || auditUserInCompany(u,options.company)));
    if(!owner) reject('Select an active responsible owner email from this company’s Audit User Directory.',400);
    patch[field]=owner.email;
  }
  const actions = ['add-action','update-action'].includes(patch.operation) ? [patch.action] : (!patch.operation || patch.operation === "save-draft") ? (patch.actions || []) : [];
  for (const action of actions) {
    const user = choices.find(user => user.name === action?.owner && user.email.toLowerCase() === String(action?.email || '').toLowerCase());
    if (user && options.company && (!auditUserInCompany(user,options.company) || !user.canRespond)) reject('Select a responsible person with respondent permission for this company.',400);
    if (!user) reject('Select an active responsible person from the Audit User Directory (excluding administrators). Refresh the directory if it has changed.',400);
    action.owner = user.name;
    action.email = user.email;
  }
}

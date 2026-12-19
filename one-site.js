'use strict';
// Febro One site management. febro.id stays the only data store: reads are JSON views of the CMS
// tables, writes are dispatched to the existing /admin handlers so every validation rule is reused.
// Only reachable through one-integration.js after HMAC verification.
const crypto=require('node:crypto');
const {Readable}=require('node:stream');
const dates=require('./dates');

// Admin routes Febro One may call. Login/logout and HTML pages are not exposed.
const WRITE_ROUTES=[
 ['POST',/^\/admin\/content\/save$/],
 ['POST',/^\/admin\/content\/\d+\/delete$/],
 ['POST',/^\/admin\/project-categories\/(add|rename|delete|move)$/],
 ['POST',/^\/admin\/settings$/],
 ['POST',/^\/admin\/media\/\d+\/\d+$/],
 ['DELETE',/^\/admin\/media\/\d+\/\d+$/],
 ['POST',/^\/admin\/cv-management\/settings$/],
 ['POST',/^\/admin\/cv-management\/\d+\/activate$/],
];
const text=html=>String(html||'').replace(/<[^>]+>/g,' ').replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/\s+/g,' ').trim();

function capture(){
 const chunks=[];
 return {statusCode:200,headers:{},headersSent:false,
  writeHead(code,h={}){this.statusCode=code;for(const [k,v] of Object.entries(h))this.headers[k.toLowerCase()]=v;this.headersSent=true;return this;},
  setHeader(k,v){this.headers[k.toLowerCase()]=v;},getHeader(k){return this.headers[k.toLowerCase()];},
  write(c){chunks.push(Buffer.from(c));return true;},end(c){if(c)chunks.push(Buffer.from(c));this.body=Buffer.concat(chunks);},
  on(){return this;},once(){return this;},emit(){return false;},destroy(){}};
}

function setup({db,dispatch,ONE_AUTH,adminKinds,entryFields,profileFields,getSettings,getCategories,cvConfig,derived=()=>({})}){
 const reply=(res,status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
 const admin=()=>db.prepare('SELECT id,email FROM admins ORDER BY id LIMIT 1').get();
 // Form writes: inject the per-call CSRF token, run the real handler, translate redirect/HTML into JSON.
 async function write(method,path,form,actor){
  if(!WRITE_ROUTES.some(([m,re])=>m===method&&re.test(path)))return {status:404,data:{error:'Action not allowed'}};
  const a=admin();if(!a)return {status:503,data:{error:'No febro.id admin account exists'}};
  const csrf=crypto.randomBytes(24).toString('hex');
  const params=new URLSearchParams();for(const [k,v] of Object.entries(form||{}))if(v!==undefined&&v!==null)params.set(k,String(v));params.set('_csrf',csrf);
  const body=Buffer.from(params.toString());
  const req=Readable.from(method==='DELETE'?[]:[body]);
  req.method=method;req.url=path;req.headers={host:'febro.id','content-type':'application/x-www-form-urlencoded','x-csrf-token':csrf};req.socket={remoteAddress:'127.0.0.1'};
  req[ONE_AUTH]={id:a.id,email:actor||a.email,csrf,expires_at:Date.now()+60000};
  const res=capture();await dispatch(req,res);
  const location=String(res.headers.location||''),type=String(res.headers['content-type']||''),raw=(res.body||Buffer.alloc(0)).toString('utf8');
  if(res.statusCode===303||res.statusCode===302){
   const q=new URL(location,'http://x').searchParams;
   if(q.get('error'))return {status:400,data:{error:q.get('error')}};
   return {status:200,data:{ok:true}};
  }
  if(res.statusCode<300){
   if(type.includes('json')){try{return {status:200,data:{ok:true,...JSON.parse(raw)}};}catch{}}
   const notice=/class="admin-(?:error|notice)"[^>]*>([\s\S]*?)<\/div>/.exec(raw)||/class="form-error"[^>]*>([\s\S]*?)<\/(?:div|p)>/.exec(raw);
   return notice?{status:400,data:{error:text(notice[1])}}:{status:200,data:{ok:true}};
  }
  const notice=/class="admin-(?:error|notice)"[^>]*>([\s\S]*?)<\/div>/.exec(raw)||/class="form-error"[^>]*>([\s\S]*?)<\/(?:div|p)>/.exec(raw);
  return {status:res.statusCode,data:{error:notice?text(notice[1]):text(raw).slice(0,300)||'febro.id rejected the request'}};
 }
 // Raw uploads (media, CV PDF) go to the handlers that already stream them to Febro Files.
 async function upload(path,bytes,actor){
  const a=admin();if(!a)return {status:503,data:{error:'No febro.id admin account exists'}};
  const csrf=crypto.randomBytes(24).toString('hex');
  const req=Readable.from([bytes]);
  req.method='POST';req.url=path;req.headers={host:'febro.id','content-type':'application/octet-stream','content-length':String(bytes.length),'x-csrf-token':csrf};req.socket={remoteAddress:'127.0.0.1'};
  req[ONE_AUTH]={id:a.id,email:actor||a.email,csrf,expires_at:Date.now()+60000};
  const res=capture();await dispatch(req,res);
  const raw=(res.body||Buffer.alloc(0)).toString('utf8');
  if(res.statusCode<300){let data={};try{data=JSON.parse(raw);}catch{}return {status:200,data:{ok:true,...data}};}
  return {status:res.statusCode,data:{error:text(raw).slice(0,300)||'Upload failed'}};
 }
 // File previews stream straight through to the caller.
 async function stream(path,res){
  const a=admin();if(!a)return reply(res,503,{error:'No febro.id admin account exists'});
  const req=Readable.from([]);req.method='GET';req.url=path;req.headers={host:'febro.id'};req.socket={remoteAddress:'127.0.0.1'};
  req[ONE_AUTH]={id:a.id,email:a.email,csrf:crypto.randomBytes(24).toString('hex'),expires_at:Date.now()+60000};
  return dispatch(req,res);
 }

 const entryView=e=>({id:e.id,kind:e.kind,title:e.title,slug:e.slug,subtitle:e.subtitle,description:e.description,body:e.body,category:e.category,tags:e.tags,company:e.company,year:e.year,period:e.period,url:e.url,startDate:e.start_date||'',endDate:e.end_date||'',enabled:!!e.enabled,featured:!!e.featured,accessMode:e.access_mode||'',views:e.views||0,createdAt:e.created_at,updatedAt:e.updated_at});
 const fileView=f=>({id:f.id,entryId:f.entry_id,role:f.role,name:f.original_name,mime:f.mime_type,size:f.byte_size,caption:f.caption||'',visibility:f.visibility,requestable:!!f.requestable,allowPreview:!!f.allow_preview,allowDownload:!!f.allow_download,sortOrder:f.sort_order,createdAt:f.created_at});
 const siteUrl=()=>String(getSettings().website||'https://febro.id').replace(/\/$/,'');

 async function handle(req,res,url,route,raw,actor){
  const method=req.method;
  try{
   if(method==='GET'&&route==='/meta')return reply(res,200,{kinds:adminKinds,entryFields:entryFields.map(([name,label,type])=>({name,label,type})),profileFields:profileFields.map(([name,label,type])=>({name,label,type})),dateModes:Object.fromEntries(Object.keys(adminKinds).map(k=>[k,dates.dateMode(k)]).filter(([,m])=>m)),derived:derived(),site:siteUrl()});
   if(method==='GET'&&route==='/overview'){
    const kinds=db.prepare('SELECT kind,count(*) total,sum(enabled) published,max(updated_at) updated FROM entries GROUP BY kind').all();
    const c=cvConfig();
    return reply(res,200,{kinds,files:db.prepare('SELECT count(*) n FROM entry_files').get().n,categories:db.prepare('SELECT count(*) n FROM project_categories').get().n,cv:{active:!!c.active_document_id,requestsEnabled:!!c.requests_enabled,versions:db.prepare('SELECT count(*) n FROM cv_documents').get().n},site:siteUrl()});
   }
   if(method==='GET'&&route==='/entries'){
    const kind=url.searchParams.get('kind')||'';
    if(!Object.hasOwn(adminKinds,kind))return reply(res,400,{error:'Unknown content type'});
    const rows=db.prepare('SELECT e.*,(SELECT count(*) FROM entry_files f WHERE f.entry_id=e.id) files FROM entries e WHERE kind=? ORDER BY featured DESC,updated_at DESC,id DESC').all(kind);
    return reply(res,200,{items:rows.map(r=>({...entryView(r),body:undefined,files:r.files}))});
   }
   const one=route.match(/^\/entries\/([1-9]\d*)$/);
   if(method==='GET'&&one){
    const e=db.prepare('SELECT * FROM entries WHERE id=?').get(Number(one[1]));if(!e)return reply(res,404,{error:'Entry not found'});
    return reply(res,200,{item:entryView(e),files:db.prepare('SELECT * FROM entry_files WHERE entry_id=? ORDER BY sort_order,id').all(e.id).map(fileView)});
   }
   if(method==='GET'&&route==='/categories'){
    const counts=db.prepare("SELECT lower(category) c,count(*) n FROM entries WHERE kind='project' GROUP BY lower(category)").all();
    return reply(res,200,{items:getCategories().map(c=>({id:c.id,name:c.name,sortOrder:c.sort_order,projects:counts.find(x=>x.c===c.name.toLowerCase())?.n||0}))});
   }
   if(method==='GET'&&route==='/settings'){
    const s=getSettings();
    return reply(res,200,{values:Object.fromEntries(profileFields.map(([k])=>[k,s[k]??''])),avatar:s.avatar?(/^https?:/.test(s.avatar)?s.avatar:siteUrl()+(s.avatar.startsWith('/')?'':'/')+s.avatar):''});
   }
   if(method==='GET'&&route==='/cv'){
    const c=cvConfig();
    return reply(res,200,{config:{activeId:c.active_document_id||null,requestsEnabled:!!c.requests_enabled,approvalHours:c.approval_hours},documents:db.prepare('SELECT id,original_name,byte_size,created_at FROM cv_documents ORDER BY id DESC').all().map(d=>({id:d.id,name:d.original_name,size:d.byte_size,createdAt:d.created_at}))});
   }
   if(method==='POST'&&route==='/action'){
    let p;try{p=JSON.parse(raw.toString('utf8'));}catch{return reply(res,400,{error:'Invalid JSON'});}
    if(!p||typeof p.path!=='string'||!['POST','DELETE'].includes(p.method)||(p.form&&typeof p.form!=='object'))return reply(res,400,{error:'Invalid action'});
    const result=await write(p.method,p.path,p.form||{},actor);
    // A new entry has no id in the form; report the one the handler just created.
    if(result.status===200&&p.path==='/admin/content/save'){
     const id=Number(p.form?.id)||db.prepare('SELECT id FROM entries WHERE kind=? ORDER BY id DESC LIMIT 1').get(String(p.form?.kind||''))?.id;
     result.data.id=id||null;
    }
    return reply(res,result.status,result.data);
   }
   const media=route.match(/^\/upload\/media\/([1-9]\d*)$/);
   if(method==='POST'&&media){
    const q=new URLSearchParams({role:url.searchParams.get('role')||'',name:url.searchParams.get('name')||''});
    const r=await upload(`/admin/media/${media[1]}?${q}`,raw,actor);return reply(res,r.status,r.data);
   }
   if(method==='POST'&&route==='/upload/cv'){
    const q=new URLSearchParams({name:url.searchParams.get('name')||'',activate:url.searchParams.get('activate')==='1'?'1':'0'});
    const r=await upload(`/admin/cv-management/upload?${q}`,raw,actor);return reply(res,r.status,r.data);
   }
   const mf=route.match(/^\/file\/media\/([1-9]\d*)\/(preview|download)$/);
   if(method==='GET'&&mf)return stream(`/media/file/${mf[1]}/${mf[2]}`,res);
   const cf=route.match(/^\/file\/cv\/([1-9]\d*)\/(preview|download)$/);
   if(method==='GET'&&cf)return stream(`/admin/cv-management/${cf[1]}/${cf[2]}`,res);
   return reply(res,404,{error:'Not found'});
  }catch(e){console.error('[one-site]',e.message);if(!res.headersSent)return reply(res,e.status||500,{error:e.status?e.message:'Site action failed'});res.destroy();}
 }
 return {handle,write};
}
module.exports={setup,WRITE_ROUTES};

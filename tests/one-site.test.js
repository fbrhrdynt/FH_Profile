'use strict';
// Febro One site management bridge: signed JSON reads + dispatched admin writes against a temp database.
const test=require('node:test'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net'),{spawn}=require('node:child_process');
const {DatabaseSync}=require('node:sqlite');
const {signature}=require('../one-integration');
const ROOT=path.resolve(__dirname,'..'),SECRET='s'.repeat(48),PREFIX='/api/integrations/one/v1';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function freePort(){const s=net.createServer();await new Promise(r=>s.listen(0,'127.0.0.1',r));const p=s.address().port;await new Promise(r=>s.close(r));return p;}
let srv;
test.before(async()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'fh-one-site-')),port=await freePort();
 const proc=spawn(process.execPath,['server.js'],{cwd:ROOT,env:{...process.env,PORT:String(port),HOST:'127.0.0.1',DATA_DIR:dir,FEBRO_ONE_CMS_SECRET:SECRET},stdio:'ignore'});
 const base=`http://127.0.0.1:${port}`;
 for(let i=0;i<80;i++){try{if((await fetch(base+'/health')).ok)break;}catch{}await sleep(75);}
 const db=new DatabaseSync(path.join(dir,'profile.sqlite'));db.prepare("INSERT INTO admins(email,password_hash) VALUES('owner@example.com','x')").run();db.close();
 srv={dir,proc,base};
});
test.after(()=>{srv.proc.kill('SIGTERM');fs.rmSync(srv.dir,{recursive:true,force:true});});
async function call(method,route,{json,bytes,sign=true}={}){
 const pathq=PREFIX+'/site'+route,ts=String(Date.now()),nonce=crypto.randomBytes(16).toString('hex');
 const body=bytes??(json===undefined?'':JSON.stringify(json));
 const signed=bytes?crypto.createHash('sha256').update(bytes).digest('hex'):body;
 const headers={'content-type':bytes?'application/octet-stream':'application/json','x-febro-timestamp':ts,'x-febro-nonce':nonce,'x-febro-actor':'tester',...(bytes?{'x-febro-body-sha256':signed}:{})};
 if(sign)headers['x-febro-signature']=signature(SECRET,ts,nonce,method,pathq.replace(/\?.*$/,'')+(pathq.includes('?')?pathq.slice(pathq.indexOf('?')):''),signed);
 const r=await fetch(srv.base+pathq,{method,headers,body:method==='GET'?undefined:body,redirect:'manual'});
 return {status:r.status,data:await r.json().catch(()=>null)};
}
const action=(m,p,form)=>call('POST','/action',{json:{method:m,path:p,form}});

test('unsigned and unknown requests are rejected; admin pages still need a session',async()=>{
 assert.equal((await call('GET','/meta',{sign:false})).status,401);
 assert.equal((await action('POST','/admin/login',{email:'x',password:'y'})).status,404);
 assert.equal((await action('POST','/admin/logout',{})).status,404);
 const r=await fetch(srv.base+'/admin/settings',{redirect:'manual'});assert.equal(r.status,303);
});

test('meta and overview describe the CMS',async()=>{
 const meta=await call('GET','/meta');assert.equal(meta.status,200);
 assert.equal(meta.data.kinds.project,'Projects');assert.ok(meta.data.entryFields.some(f=>f.name==='body'));assert.ok(meta.data.profileFields.some(f=>f.name==='skills_json'));
 const o=await call('GET','/overview');assert.equal(o.status,200);assert.ok(Array.isArray(o.data.kinds));
});

test('entries are created, validated, edited and deleted through the real admin handlers',async()=>{
 const bad=await action('POST','/admin/content/save',{kind:'post',title:''});
 assert.equal(bad.status,400);assert.match(bad.data.error,/Title is required/);
 const made=await action('POST','/admin/content/save',{kind:'post',title:'Hello from One',body:'Body',enabled:'1'});
 assert.equal(made.status,200);assert.ok(made.data.id);
 const list=await call('GET','/entries?kind=post');const item=list.data.items.find(x=>x.id===made.data.id);
 assert.equal(item.title,'Hello from One');assert.equal(item.slug,'hello-from-one');assert.equal(item.enabled,true);
 const edit=await action('POST','/admin/content/save',{id:made.data.id,kind:'post',title:'Hello again',slug:'hello-from-one',body:'Body 2'});
 assert.equal(edit.status,200);
 const one=await call('GET','/entries/'+made.data.id);assert.equal(one.data.item.title,'Hello again');assert.equal(one.data.item.enabled,false);assert.deepEqual(one.data.files,[]);
 const page=await fetch(srv.base+'/posts/hello-from-one');assert.equal(page.status,404,'hidden after edit without enabled');
 assert.equal((await action('POST',`/admin/content/${made.data.id}/delete`,{})).status,200);
 assert.equal((await call('GET','/entries/'+made.data.id)).status,404);
});

test('categories and project validation',async()=>{
 assert.equal((await action('POST','/admin/project-categories/add',{name:'Bridge Test Cat'})).status,200);
 const dup=await action('POST','/admin/project-categories/add',{name:'Bridge Test Cat'});assert.equal(dup.status,400);assert.match(dup.data.error,/already exists/);
 const cats=(await call('GET','/categories')).data.items;const os_=cats.find(c=>c.name==='Bridge Test Cat');assert.ok(os_);
 const noCat=await action('POST','/admin/content/save',{kind:'project',title:'P1',category:'Nope'});assert.equal(noCat.status,400);assert.match(noCat.data.error,/category/i);
 assert.equal((await action('POST','/admin/content/save',{kind:'project',title:'P1',category:'Bridge Test Cat',access_mode:'detail'})).status,200);
 const del=await action('POST','/admin/project-categories/delete',{id:os_.id});assert.equal(del.status,400);assert.match(del.data.error,/Move projects/);
});

test('settings save every profile field and reject invalid input',async()=>{
 const cur=(await call('GET','/settings')).data.values;
 const ok=await action('POST','/admin/settings',{...cur,site_name:'Febro Test',location:'Jakarta'});assert.equal(ok.status,200);
 const after=(await call('GET','/settings')).data.values;assert.equal(after.site_name,'Febro Test');assert.equal(after.location,'Jakarta');assert.equal(after.skills_json,cur.skills_json);
 const bad=await action('POST','/admin/settings',{...after,email:'not-an-email'});assert.equal(bad.status,400);assert.match(bad.data.error,/Invalid email/);
});

test('uploads must match the signed digest',async()=>{
 const pathq=PREFIX+'/site/upload/cv?name=a.pdf',ts=String(Date.now()),nonce=crypto.randomBytes(16).toString('hex'),bytes=Buffer.from('%PDF-1.4 x %%EOF');
 const fake='0'.repeat(64);
 const r=await fetch(srv.base+pathq,{method:'POST',headers:{'x-febro-timestamp':ts,'x-febro-nonce':nonce,'x-febro-body-sha256':fake,'x-febro-signature':signature(SECRET,ts,nonce,'POST',pathq,fake)},body:bytes});
 assert.equal(r.status,400);
});

test('closed browser admin is an ordinary 404 with no trace',async()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'fh-admin-off-')),port=await freePort();
 const proc=spawn(process.execPath,['server.js'],{cwd:ROOT,env:{...process.env,PORT:String(port),HOST:'127.0.0.1',DATA_DIR:dir,FEBRO_ADMIN_WEB:'off',FEBRO_ONE_URL:'https://one.example',FEBRO_ONE_CMS_SECRET:SECRET},stdio:'ignore'});
 const base=`http://127.0.0.1:${port}`;
 try{
  for(let i=0;i<80;i++){try{if((await fetch(base+'/health')).ok)break;}catch{}await sleep(75);}
  const missing=await (await fetch(base+'/definitely-not-a-page')).text();
  for(const route of ['/admin','/admin/','/admin/login','/admin/cv-requests','/admin/contact-messages','/admin/access-requests/4','/admin/content/7/edit','/admin/settings','/admin-datatable.js','/admin-table-fix.css']){
   const r=await fetch(base+route,{redirect:'manual'});assert.equal(r.status,404,route);assert.equal(r.headers.get('location'),null,route);
   assert.equal(await r.text(),missing,route+' looks exactly like any missing page');
  }
  const login=await fetch(base+'/admin/login',{method:'POST',body:'email=a&password=b',headers:{'content-type':'application/x-www-form-urlencoded'},redirect:'manual'});assert.equal(login.status,404);
  const robots=await (await fetch(base+'/robots.txt')).text();assert.doesNotMatch(robots,/admin/);
  const html=await (await fetch(base+'/')).text();assert.doesNotMatch(html,/one\.example|\/admin/,'public pages do not reveal the admin or Febro One');
  assert.equal((await fetch(base+'/')).status,200,'public site unaffected');
  // Febro One writes still reach the handlers while the browser admin is closed.
  const db=new DatabaseSync(path.join(dir,'profile.sqlite'));db.prepare("INSERT INTO admins(email,password_hash) VALUES('owner@example.com','x')").run();db.close();
  const route=PREFIX+'/site/action',body=JSON.stringify({method:'POST',path:'/admin/content/save',form:{kind:'post',title:'Written while closed'}}),ts=String(Date.now()),nonce=crypto.randomBytes(16).toString('hex');
  const w=await fetch(base+route,{method:'POST',headers:{'content-type':'application/json','x-febro-timestamp':ts,'x-febro-nonce':nonce,'x-febro-signature':signature(SECRET,ts,nonce,'POST',route,body)},body});
  assert.equal(w.status,200);assert.ok((await w.json()).id);
 }finally{proc.kill('SIGTERM');fs.rmSync(dir,{recursive:true,force:true});}
});

'use strict';
// Starter entries must not come back after the owner deletes them and the server restarts.
const test=require('node:test'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const run=(dir,code)=>execFileSync(process.execPath,['-e',code],{cwd:path.join(__dirname,'..'),env:{...process.env,DATA_DIR:dir},encoding:'utf8'}).trim();
test('deleted starter and ecosystem projects stay deleted across restarts',()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'febro-seed-'));
 try{
  const count=`const {db}=require('./db');console.log(db.prepare("SELECT count(*) n FROM entries WHERE slug IN ('febro-files','ls-itinerary')").get().n)`;
  assert.equal(run(dir,count),'2');
  run(dir,`const {db}=require('./db');db.prepare("DELETE FROM entries WHERE slug IN ('febro-files','ls-itinerary')").run()`);
  assert.equal(run(dir,count),'0');
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
});

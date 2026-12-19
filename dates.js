'use strict';
// Structured dates for CV-style entries. Each entry stores start_date / end_date as YYYY-MM; the
// display text in `period` and the sort key in `year` are derived from them, so the owner enters a
// date once. An empty end_date on a range kind means the entry is still ongoing ("Present").
const RANGE_KINDS=new Set(['experience','education','organization']);
const SINGLE_KINDS=new Set(['assignment','training','certification','achievement']);
const dateMode=kind=>RANGE_KINDS.has(kind)?'range':SINGLE_KINDS.has(kind)?'single':'';
const MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const LONG=['January','February','March','April','May','June','July','August','September','October','November','December'];
const validMonth=v=>/^\d{4}-(0[1-9]|1[0-2])$/.test(String(v||''));

// "Aug 2022", "August 2022", "2022-08" or "2022" -> "2022-08" ("2022" becomes January).
function parseOne(text){
 const s=String(text||'').trim();
 let m=/^(\d{4})-(\d{2})$/.exec(s);if(m&&validMonth(s))return s;
 m=/^([A-Za-z]{3,9})\.?\s+(\d{4})$/.exec(s);
 if(m){const i=MONTHS.findIndex(x=>x.toLowerCase()===m[1].slice(0,3).toLowerCase());if(i>=0)return `${m[2]}-${String(i+1).padStart(2,'0')}`;}
 m=/^(\d{4})$/.exec(s);if(m)return `${m[1]}-01`;
 return '';
}
// Reads the old free-text fields so existing entries get structured dates once.
function parseLegacy(period,year){
 const parts=String(period||'').split(/\s+[–—-]\s+/);
 const start=parseOne(parts[0])||parseOne(year);
 if(!start)return null;
 if(parts.length<2)return {start,end:''};
 const endText=parts[1].trim();
 return {start,end:/^(present|now|sekarang|current)$/i.test(endText)?'':parseOne(endText)};
}
const label=(ym,long=false)=>{if(!validMonth(ym))return '';const [y,m]=ym.split('-');return `${(long?LONG:MONTHS)[Number(m)-1]} ${y}`;};
// Derived columns for a save: period (display) and year (sort key, YYYY-MM).
function derive(kind,start,end){
 const mode=dateMode(kind);
 if(!mode||!validMonth(start))return null;
 if(mode==='single')return {period:label(start,true),year:start,end_date:''};
 return {period:`${label(start)} – ${validMonth(end)?label(end):'Present'}`,year:start,end_date:validMonth(end)?end:''};
}
module.exports={dateMode,validMonth,parseLegacy,derive,RANGE_KINDS,SINGLE_KINDS};

'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const dates=require('../dates');
test('legacy free-text periods become structured dates',()=>{
 assert.deepEqual(dates.parseLegacy('Aug 2022 – Oct 2026','2022'),{start:'2022-08',end:'2026-10'});
 assert.deepEqual(dates.parseLegacy('Nov 2026 – Present','2026'),{start:'2026-11',end:''});
 assert.deepEqual(dates.parseLegacy('September 2026','2026-09'),{start:'2026-09',end:''});
 assert.equal(dates.parseLegacy('','') ,null);
});
test('period and sort key are derived from the dates',()=>{
 assert.deepEqual(dates.derive('experience','2022-08',''),{period:'Aug 2022 – Present',year:'2022-08',end_date:''});
 assert.deepEqual(dates.derive('experience','2022-08','2026-10'),{period:'Aug 2022 – Oct 2026',year:'2022-08',end_date:'2026-10'});
 assert.deepEqual(dates.derive('training','2026-07','2026-09'),{period:'July 2026',year:'2026-07',end_date:''});
 assert.equal(dates.derive('project','2026-01',''),null);
 assert.equal(dates.validMonth('2026-13'),false);
});

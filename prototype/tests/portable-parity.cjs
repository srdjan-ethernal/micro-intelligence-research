'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const directory=process.argv[2];
const context={window:{},Response,console};vm.createContext(context);
for(const name of ['demo-data.js','offline.js'])vm.runInContext(fs.readFileSync(path.join(directory,name),'utf8'),context);
function normalize(result){result=JSON.parse(JSON.stringify(result));delete result.origin;return result;}
(async()=>{const cases=JSON.parse(fs.readFileSync(path.join(directory,'cases.json'),'utf8'));for(const item of cases){const response=await context.window.fetch('/api/query',{body:JSON.stringify(item.body)});const result=await response.json();assert.equal(response.status,200,JSON.stringify(result));assert.deepEqual(normalize(result),normalize(item.expected));}console.log(cases.length+' portable query cases passed');})().catch(error=>{console.error(error);process.exitCode=1;});

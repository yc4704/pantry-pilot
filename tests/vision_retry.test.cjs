const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

async function fixture(recognize) {
  const {ApiError}=await import('../static/mobile/api.js');
  const source=fs.readFileSync('static/mobile/app.js','utf8');
  const start=source.indexOf('const scanState =');
  const code=source.slice(start >= 0 ? start : source.indexOf('async function scanPhoto('),source.indexOf('async function openAddManual('));
  let now=100000, preparations=0, manual=0, html='';
  const controls={};
  const state={ingredients:{},chat:{messages:[]}};
  const ctx=vm.createContext({state,ApiError,Date:{now:()=>now},
    prepareImage:async()=>{preparations++;return {blob:'same-prepared-photo',thumb:'data:image/jpeg;base64,test'};},
    api:{recognize},ensureCatalog:async()=>{},loadChat:async()=>{},busy:()=>{},closeSheet:()=>{},
    route:()=>{},location:{hash:'#/avo'},esc:String,toast:()=>{},toastError:()=>{},
    openAddManual:()=>{manual++;},openScanSheet:()=>{},clearTimeout:()=>{},setTimeout:()=>1,
    document:{getElementById:()=>null},
    openSheet:(markup,bind)=>{html=markup;bind({querySelector:selector=>{
      if(!markup.includes(selector.slice(1))) return null;
      return controls[selector]={};
    }});}});
  vm.runInContext(code,ctx);
  return {ctx,controls,state,advance:n=>now+=n,preparations:()=>preparations,manual:()=>manual,html:()=>html,ApiError};
}

test('photo survives throttling, blocks early retry, then retries the same bytes without preparing again',async()=>{
  let calls=0;
  const f=await fixture(async blob=>{
    assert.equal(blob,'same-prepared-photo');
    if(++calls===1) throw new f.ApiError(429,'Vision busy','',{retryable:true,retry_after:30,request_id:'photo-ref'});
    return {items:[]};
  });
  await vm.runInContext('scanPhoto("file")',f.ctx);
  assert.match(f.html(),/photo-ref/);
  assert.ok(f.controls['#scan-retry']);
  await vm.runInContext('scanPhoto()',f.ctx);
  assert.equal(calls,1);
  f.advance(31000);
  await f.controls['#scan-retry'].onclick();
  assert.equal(calls,2);
  assert.equal(f.preparations(),1);
  assert.equal(vm.runInContext('scanState.photo',f.ctx),null);
  assert.equal(f.state.chat.messages.length,2);
});

test('quota failure offers manual entry without timed retry and discards retained photo',async()=>{
  const f=await fixture(async()=>{throw new f.ApiError(503,'Quota exhausted','',{error_code:'vision_quota_exhausted'});});
  await vm.runInContext('scanPhoto("file")',f.ctx);
  assert.match(f.html(),/Quota exhausted/);
  assert.equal(f.controls['#scan-retry'],undefined);
  f.controls['#scan-fallback'].onclick();
  assert.equal(f.manual(),1);
  assert.equal(vm.runInContext('scanState.photo',f.ctx),null);
});

test('duplicate photo submissions do not upload twice',async()=>{
  let calls=0, release;
  const f=await fixture(()=>{calls++;return new Promise(resolve=>{release=()=>resolve({items:[]});});});
  const first=vm.runInContext('scanPhoto("file")',f.ctx);
  await Promise.resolve();
  await vm.runInContext('scanPhoto("file")',f.ctx);
  assert.equal(calls,1);
  release();await first;
  assert.equal(f.preparations(),1);
});

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function chatCode() {
  const src = fs.readFileSync('static/mobile/app.js', 'utf8');
  return src.slice(src.indexOf('async function sendChat('), src.indexOf('// ================= router'));
}

test('quick controls use the direct endpoint during model cooldown and keep free-text context intact', async () => {
  const { api, ApiError, TIMEZONE } = await import('../static/mobile/api.js');
  const old = global.fetch;
  const requests = [];
  global.fetch = async (url, options) => {
    requests.push({url, body:JSON.parse(options.body)});
    return new Response(JSON.stringify({conversation_id:'conversation',version:requests.length + 2,
      action:'summary',text:'Saved menu',context:{date:'2026-12-07',meals:[]},model:null}));
  };
  const meal = {meal:'lunch',date:'2026-12-09',title:'Rice'};
  const state = {chat:{id:'conversation',version:2,messages:[],context:meal,
    cooldownUntil:Date.now()+60000,retry:{text:'earlier complex request',payload:{version:2}}}};
  const context = vm.createContext({state, api, ApiError, Date, drawChat:()=>{},toast:()=>{},storeChatId:()=>{}});
  vm.runInContext(chatCode(), context);
  try {
    for (const action of ['summary_today', 'replace_dinner_today', 'replace_lunch_tomorrow']) {
      await vm.runInContext(`sendQuickAction('${action}')`, context);
    }
    assert.equal(requests.length, 3);
    assert.deepEqual(requests.map(r=>r.url), Array(3).fill('/api/chat/actions'));
    assert.deepEqual(requests[0].body, {action:'summary_today',version:2,conversation_id:'conversation',timezone:TIMEZONE});
    assert.equal(requests[2].body.version, 4);
    assert.equal(state.chat.retry, null); // An old retry cannot reuse a stale conversation version.
    assert.equal(state.chat.context, meal);
    state.chat.cooldownUntil = 0;
    await vm.runInContext('sendChat("Make this meal peanut-free")', context);
    assert.equal(requests[3].url, '/api/chat');
    assert.equal(requests[3].body.text, 'For my lunch on 2026-12-09 (now Rice): Make this meal peanut-free');
  } finally {global.fetch=old;}
});

test('quick controls block double submissions and surface conflicts without saving', async () => {
  const { ApiError } = await import('../static/mobile/api.js');
  const state = {chat:{id:'conversation',version:2,messages:[],context:null}};
  let release, calls = 0;
  const context = vm.createContext({state,ApiError,Date,drawChat:()=>{},toast:()=>{},storeChatId:()=>{},
    api:{chatAction:()=>{calls++;return new Promise((_,reject)=>{release=()=>reject(new ApiError(409,'Conversation changed.'));});},
      chatHistory:async()=>({version:3})}});
  vm.runInContext(chatCode(),context);
  const first=vm.runInContext('sendQuickAction("replace_dinner_today")',context);
  await vm.runInContext('sendQuickAction("replace_dinner_today")',context);
  assert.equal(calls,1);
  release(); await first;
  assert.equal(state.chat.version,3);
  assert.match(state.chat.messages.at(-1).text,/Conversation changed/);
  assert.equal(state.chat.pending,false);
  assert.equal(state.chat.retry,null);
});

test('failed free text offers explicit alternatives without silently performing a different action', async () => {
  const { ApiError } = await import('../static/mobile/api.js');
  const state = {chat:{id:null,version:0,messages:[],context:null}};
  const context=vm.createContext({state,ApiError,Date,drawChat:()=>{},toast:()=>{},storeChatId:()=>{},
    api:{chat:async()=>{throw new ApiError(503,'Quota exhausted.','',{error_code:'model_quota_exhausted'});},
      chatAction:()=>{throw new Error('must not automatically simplify free text');}}});
  vm.runInContext(chatCode(),context);
  await vm.runInContext('sendChat("Swap lunch without peanuts or chicken")',context);
  assert.equal(state.chat.failed,true);
  assert.equal(state.chat.retry,null);
  assert.equal(state.chat.messages[0].text,'Swap lunch without peanuts or chicken');
  assert.match(state.chat.messages.at(-1).text,/quick actions|Today/i);
});

test('failed submission keeps editable draft; success only clears the text actually sent', async () => {
  const { ApiError } = await import('../static/mobile/api.js');
  const input={value:'Make dinner peanut-free'};
  const state={chat:{id:null,version:0,messages:[],context:null}};
  let fail=true, editWhilePending=false;
  const context=vm.createContext({state,ApiError,Date,drawChat:()=>{},toast:()=>{},storeChatId:()=>{},
    document:{getElementById:()=>input},api:{chat:async()=>{
      if(fail) throw new ApiError(503,'Unavailable');
      if(editWhilePending) input.value='My next question';
      return {conversation_id:'c',version:1,action:'summary',text:'Saved menu',context:{}};
    }}});
  vm.runInContext(chatCode(),context);
  await vm.runInContext('submitChat({preventDefault(){}})',context);
  assert.equal(input.value,'Make dinner peanut-free');
  fail=false; editWhilePending=true;
  await vm.runInContext('submitChat({preventDefault(){}})',context);
  assert.equal(input.value,'My next question');
  editWhilePending=false;
  await vm.runInContext('submitChat({preventDefault(){}})',context);
  assert.equal(input.value,'');
});

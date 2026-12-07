const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('API preserves error category, correlation ID and server retry delay without replaying POST', async () => {
  const { api } = await import('../static/mobile/api.js');
  const old = global.fetch;
  let calls = 0;
  global.fetch = async () => {
    calls++;
    return new Response(JSON.stringify({detail: 'GLM is rate-limited.', error_code: 'model_rate_limited',
      retryable: true, retry_after: 30, request_id: 'abc123'}), {status: 429, headers: {'Retry-After': '45'}});
  };
  try {
    await assert.rejects(api.chat({text:'Swap dinner', version:0}), e => {
      assert.equal(e.code, 'model_rate_limited');
      assert.equal(e.retryAfter, 45);
      assert.equal(e.requestId, 'abc123');
      assert.equal(e.retryable, true);
      return true;
    });
    assert.equal(calls, 1);
  } finally { global.fetch = old; }
});

test('chat keeps precise error and original payload, blocks early clicks, retries once after cooldown', async () => {
  const { ApiError } = await import('../static/mobile/api.js');
  const src = fs.readFileSync('static/mobile/app.js', 'utf8');
  const code = src.slice(src.indexOf('async function sendChat('), src.indexOf('// ================= router'));
  const state = {chat: {id:'conversation', version:2, messages:[], context:{meal:'dinner',date:'2026-12-07',title:'Rice'}}};
  let now = 100000;
  const calls = [];
  const error = new ApiError(429, 'GLM is rate-limited.', 'GLM is rate-limited.',
    {error_code:'model_rate_limited',retryable:true,retry_after:30,request_id:'request-123'});
  const context = vm.createContext({state, ApiError, Date:{now:()=>now},
    drawChat:()=>{}, toast:()=>{}, storeChatId:()=>{},
    api:{chat: async payload => {calls.push(payload); if(calls.length===1) throw error;
      return {conversation_id:'conversation',version:3,action:'summary',text:'Done',context:{}};}}
  });
  vm.runInContext(code, context);
  await vm.runInContext('sendChat("Swap dinner")', context);
  assert.match(state.chat.messages.at(-1).text, /rate-limited/);
  assert.match(state.chat.messages.at(-1).text, /request-123/);
  assert.ok(state.chat.retry);
  await vm.runInContext('sendChat("Swap dinner")', context);
  assert.equal(calls.length, 1);
  now += 31000;
  state.chat.context = null; // Navigation must not change the retry's requested date/meal.
  await vm.runInContext('sendChat(state.chat.retry.text, state.chat.retry.payload)', context);
  assert.equal(calls.length, 2);
  assert.deepEqual(calls[0], calls[1]);
  assert.equal(state.chat.version, 3);
  assert.equal(state.chat.retry, null);
});

test('quota failure offers no timed replay and double submissions remain blocked', async () => {
  const { ApiError } = await import('../static/mobile/api.js');
  const src = fs.readFileSync('static/mobile/app.js', 'utf8');
  const code = src.slice(src.indexOf('async function sendChat('), src.indexOf('// ================= router'));
  const state = {chat:{id:null,version:0,messages:[],context:null}};
  let release, calls=0;
  const context=vm.createContext({state,ApiError,Date,drawChat:()=>{},toast:()=>{},storeChatId:()=>{},
    api:{chat:()=>{calls++;return new Promise((_,reject)=>{release=()=>reject(new ApiError(503,
      'Quota exhausted.', '', {error_code:'model_quota_exhausted',retryable:false}));});}}});
  vm.runInContext(code,context);
  const first=vm.runInContext('sendChat("Swap dinner")',context);
  await vm.runInContext('sendChat("Swap dinner")',context);
  assert.equal(calls,1);
  release(); await first;
  assert.equal(state.chat.retry,null);
  assert.equal(state.chat.pending,false);
  assert.match(state.chat.messages.at(-1).text,/Quota exhausted/);
});

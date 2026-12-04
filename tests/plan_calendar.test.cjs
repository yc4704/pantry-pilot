const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function harness() {
  const elements = new Map();
  const document = {
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, {addEventListener(){}, querySelectorAll(){return [];}});
      return elements.get(id);
    },
    querySelectorAll(){return [];}
  };
  const context = vm.createContext({document, fetch: () => new Promise(() => {})});
  vm.runInContext(fs.readFileSync('static/app.js', 'utf8'), context);
  vm.runInContext(`
    actualProfile=profile; drawMenu=()=>{}; showAssessment=()=>{}; profile=()=>({});
    catalog={recipes:[]};
    testPlan={meals:[],assessment:{passed:true},mode:'manual',week_start:'2026-12-07',timezone:'Asia/Shanghai'};
    sent=[]; api=async (url,body)=>{sent.push(body);return {...testPlan,...body};};
  `, context);
  return {context, elements};
}

test('loading a future week then editing retains its date after markDirty', async () => {
  const {context, elements} = harness();
  vm.runInContext('showProposal(testPlan); markDirty();', context);
  await elements.get('check').onclick();
  const sent = vm.runInContext('sent[0]', context);
  assert.equal(sent.week_start, '2026-12-07');
  assert.equal(sent.timezone, 'Asia/Shanghai');
});

test('starting a fresh manual menu clears the previous calendar', async () => {
  const {context, elements} = harness();
  vm.runInContext('showProposal(testPlan);', context);
  elements.get('starter').onclick();
  await elements.get('check').onclick();
  assert.equal(vm.runInContext('sent[0].week_start', context), undefined);
});

test('manual edit retains approved day type overrides', async () => {
  const {context, elements} = harness();
  vm.runInContext("testPlan.day_types={'4':'rest'}; showProposal(testPlan); markDirty();", context);
  await elements.get('check').onclick();
  assert.equal(vm.runInContext("sent[0].day_types['4']", context), 'rest');
});

test('existing form preserves training targets loaded from the mobile profile', () => {
  const {context, elements} = harness();
  elements.get('profile-form').reportValidity=()=>true;
  vm.runInContext(`
    catalog.ingredients={};
    applyProfile({training_days:[1,4],training_targets:{kcal_min:1800,kcal_max:2200,protein_min:80},rest_targets:null});
    preserved=actualProfile();
  `, context);
  assert.equal(vm.runInContext('preserved.training_targets.kcal_min', context), 1800);
  assert.equal(vm.runInContext('preserved.training_days.join(",")', context), '1,4');
  assert.equal(vm.runInContext('preserved.rest_targets', context), null);
});

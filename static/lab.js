'use strict';
const $ = id => document.getElementById(id);
function node(parent, tag, value, cls) {
  const el = document.createElement(tag);
  el.textContent = value;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
}
function metric(parent, label, baseline, result) {
  const item = node(parent, 'div', '', 'lab-metric');
  node(item, 'small', label);
  node(item, 'b', baseline + ' → ' + result);
}
function render(data) {
  const b = data.baseline, e = data.experiment;
  $('scenario-name').textContent = data.scenario;
  $('lab-metrics').replaceChildren();
  metric($('lab-metrics'), 'Proposed requests', b.planned, e.planned);
  metric($('lab-metrics'), 'Critical requests planned', b.critical_planned + '/' + b.critical_total, e.critical_planned + '/' + e.critical_total);
  metric($('lab-metrics'), 'Waiting requests', b.waiting, e.waiting);
  const before = new Map(b.requests.map(r => [r.id, r]));
  $('lab-requests').replaceChildren();
  for (const r of e.requests) {
    const row = node($('lab-requests'), 'article', '', 'lab-row');
    node(row, 'h3', r.id + ' · ' + r.zone + ' · ' + r.priority);
    node(row, 'p', r.qty + ' ' + r.unit + ' · ' + r.supply + ' · ' + r.hub);
    node(row, 'span', before.get(r.id).outcome + ' → ' + r.outcome, 'tag ' + (r.outcome === 'Waiting' ? 'negative' : 'positive'));
    if (r.vehicle) node(row, 'p', r.vehicle + ' · ' + r.corridor);
    node(row, 'p', r.reason);
  }
  $('lab-stock').replaceChildren();
  for (const s of e.stock) {
    const tr = node($('lab-stock'), 'tr', '');
    node(tr, 'th', s.name + ' (' + s.unit + ')').scope = 'row';
    for (const k of ['available','held','remaining']) node(tr, 'td', String(s[k]));
  }
  $('lab-assumptions').replaceChildren();
  for (const assumption of data.assumptions) node($('lab-assumptions'), 'li', assumption);
  $('lab-results').hidden = false;
}
async function run(event) {
  event?.preventDefault();
  if (!$('lab-form').reportValidity() || $('run-lab').disabled) return;
  const button = $('run-lab'), status = $('lab-status');
  button.disabled = true;
  status.classList.remove('error');
  status.textContent = 'Comparing fictional planning scenarios…';
  try {
    const input = Object.fromEntries(['scenario','zone','supply','priority'].map(id => [id,$(id).value]));
    input.quantity = Number($('quantity').value);
    const response = await fetch('/api/lab/preview', {method:'POST', headers:{'Content-Type':'application/json','X-ReliefSwarm':'1'}, body:JSON.stringify(input)});
    const data = await response.json();
    if (!response.ok) throw Error(data.error || 'Experiment unavailable.');
    render(data);
    status.textContent = 'Comparison complete. No workspace data changed.';
  } catch (error) {
    $('lab-results').hidden = true;
    status.textContent = error.message;
    status.classList.add('error');
  } finally { button.disabled = false; }
}
$('lab-form').addEventListener('submit', run);
run();

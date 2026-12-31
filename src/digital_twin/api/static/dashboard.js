const $ = (id) => document.getElementById(id);
let dataCache = {};
let toastTimer;

$('today').textContent = new Intl.DateTimeFormat(undefined, {
  weekday: 'short', month: 'short', day: 'numeric',
}).format(new Date());

function headers() {
  return {
    authorization: `Bearer ${sessionStorage.getItem('dt-token') || ''}`,
    'content-type': 'application/json',
  };
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: { ...headers(), ...(options.headers || {}) },
    });
  } catch {
    throw new Error('Could not reach the local dashboard service. Check that it is running and try again.');
  }

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return body;
}

function toast(message) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').classList.remove('hidden');
  toastTimer = setTimeout(() => $('toast').classList.add('hidden'), 3200);
}

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character]);
}

function empty(text) {
  return `<div class="empty">${esc(text)}</div>`;
}

function showWorkspace() {
  $('locked').classList.add('hidden');
  $('workspace').classList.remove('hidden');
}

function showLocked() {
  $('workspace').classList.add('hidden');
  $('locked').classList.remove('hidden');
  $('token').value = '';
  sessionStorage.removeItem('dt-token');
}

function setBusy(button, busy, label) {
  if (!button) return;
  if (busy) {
    button.dataset.originalLabel = button.textContent;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    if (label) button.textContent = label;
  } else {
    button.disabled = false;
    button.removeAttribute('aria-busy');
    if (button.dataset.originalLabel) {
      button.textContent = button.dataset.originalLabel;
      delete button.dataset.originalLabel;
    }
  }
}

async function withBusy(button, label, action) {
  setBusy(button, true, label);
  try {
    await action();
  } catch (error) {
    toast(error.message || 'Something went wrong. Please try again.');
  } finally {
    setBusy(button, false);
  }
}

async function saveToken(button) {
  const token = $('token').value.trim();
  if (!token) {
    toast('Enter your dashboard access token to continue.');
    $('token').focus();
    return;
  }
  sessionStorage.setItem('dt-token', token);
  await withBusy(button, 'Checking…', async () => {
    try {
      await refresh();
      $('token').value = '';
      toast('Workspace unlocked');
    } catch (error) {
      showLocked();
      throw error;
    }
  });
}

function logout() {
  showLocked();
}

async function refresh() {
  try {
    const paths = [
      '/api/status', '/api/tasks', '/api/approvals', '/api/campaigns',
      '/api/projects', '/api/messages', '/api/logs', '/api/trading', '/api/memory',
    ];
    const [status, tasks, approvals, campaigns, projects, messages, logs, trading, memory] =
      await Promise.all(paths.map((path) => request(path)));
    dataCache = { status, tasks, approvals, campaigns, projects, messages, logs, trading, memory };
    showWorkspace();
    render();
  } catch (error) {
    if (/authentication|unauthorized/i.test(error.message)) showLocked();
    throw error;
  }
}

function render() {
  const data = dataCache;
  const status = data.status;
  $('statusText').textContent = `${status.state} · ${status.safe_mode ? 'Safe mode' : 'Safe mode off'}`;
  $('statusPill').classList.toggle('safe', status.safe_mode);
  $('taskCount').textContent = data.tasks.filter((task) => ['queued', 'pending_approval', 'approved'].includes(task.status)).length;
  $('approvalCount').textContent = data.approvals.length;
  $('memoryCount').textContent = data.memory.length;
  $('campaignCount').textContent = data.campaigns.filter((campaign) => ['idea', 'draft'].includes(campaign.status)).length;
  $('approvalBadge').textContent = `${data.approvals.length} pending`;
  $('memoryMode').textContent = status.memory_mode === 'local_embeddings' ? 'Local semantic search' : 'Keyword search';

  $('tasksList').innerHTML = data.tasks.slice(0, 6).map((task) => `
    <div class="item"><div class="item-main"><div class="item-title">${esc(task.action)}</div>
    <div class="item-meta">Tier ${esc(task.tier)} · ${esc(task.status)} · #${esc(task.id)}</div></div>
    <span class="badge ${task.status === 'pending_approval' ? 'amber' : ''}">${esc(task.status)}</span></div>`).join('') || empty('Your task queue is clear.');

  $('approvalList').innerHTML = data.approvals.map((approval) => `
    <div class="item"><div class="item-main"><div class="item-title">${esc(approval.action)}</div>
    <div class="item-meta">Tier 3 · Task #${esc(approval.id)}</div></div>
    <div class="item-actions"><button class="btn small" onclick="decide(${Number(approval.id)},true,this)">Approve</button>
    <button class="btn danger small" onclick="decide(${Number(approval.id)},false,this)">Reject</button></div></div>`).join('') || empty('No actions are waiting for approval.');

  $('projectList').innerHTML = data.projects.map((project) => `
    <div class="item"><div class="item-main"><div class="item-title">${esc(project.name)}</div>
    <div class="item-meta">${project.exists ? esc(project.path) : 'Repository path not configured'}</div></div>
    <span class="badge ${project.exists ? 'green' : ''}">${project.exists ? 'Connected' : 'Not found'}</span></div>`).join('') || empty('No projects are configured.');

  $('campaignsList').innerHTML = data.campaigns.slice(-4).reverse().map((campaign) => `
    <div class="item"><div class="item-main"><div class="item-title">${esc(campaign.channel)}</div>
    <div class="item-meta">${esc(campaign.content)}</div></div><span class="badge">${esc(campaign.status)}</span></div>`).join('') || empty('No campaign items yet.');
  const inbox = data.messages.inbox || [];
  $('messagesList').innerHTML = inbox.slice(-3).reverse().map((message) => `
    <div class="item"><div class="item-main"><div class="item-title">${esc(message.subject)}</div>
    <div class="item-meta">${esc(message.sender)} · ${esc(message.urgency)}</div></div><span class="badge">Mock</span></div>`).join('') || empty('The mock inbox is clear.');

  $('tradingInfo').innerHTML = `
    <div class="metric"><span>Mode</span><b>Read only</b></div>
    <div class="metric"><span>API</span><b>${esc(data.trading.api_status)}</b></div>
    <div class="metric"><span>Circuit breaker</span><b>${data.trading.circuit_breaker ? 'Triggered' : 'Clear'}</b></div>`;
  $('systemInfo').innerHTML = `
    <div class="metric"><span>Adapters</span><b>${esc(status.adapter_mode)}</b></div>
    <div class="metric"><span>Handover</span><b>${status.handover_mode ? 'On' : 'Off'}</b></div>
    <div class="metric"><span>Memory</span><b>${esc(status.memory_mode || 'local')}</b></div>`;
  $('logsList').innerHTML = data.logs.slice(0, 5).map((entry) => `
    <div class="item"><div class="item-main"><div class="item-title">${esc(entry.action)} <span class="badge">${esc(entry.outcome)}</span></div>
    <div class="item-meta">${esc(entry.detail)} · ${esc(entry.created_at)}</div></div></div>`).join('') || empty('No activity has been recorded.');
  renderMemory(data.memory);
}

function renderMemory(items) {
  $('memoryItems').innerHTML = items.map((item) => `
    <article class="memory-card"><div class="memory-card-top"><span class="memory-cat">${esc(item.category)}</span><span class="item-meta">#${esc(item.id)}</span></div>
    <div class="memory-text">${esc(item.content)}</div><div class="memory-actions">
    <button class="btn outline small" data-edit="${Number(item.id)}">Edit</button>
    <button class="btn danger small" data-delete="${Number(item.id)}">Delete</button></div></article>`).join('') || empty('No memory matches this view.');
  $('memoryItems').querySelectorAll('[data-edit]').forEach((button) => {
    button.onclick = () => editMemory(items.find((item) => item.id === Number(button.dataset.edit)), button);
  });
  $('memoryItems').querySelectorAll('[data-delete]').forEach((button) => {
    button.onclick = () => deleteMemory(Number(button.dataset.delete), button);
  });
}

async function refreshMemory(button) {
  await withBusy(button, 'Loading…', async () => {
    const items = await request('/api/memory');
    $('memoryQuery').value = '';
    $('memoryMode').textContent = dataCache.status?.memory_mode === 'local_embeddings' ? 'Local semantic search' : 'Keyword search';
    renderMemory(items);
  });
}

async function searchMemory(button) {
  const query = $('memoryQuery').value.trim();
  if (!query) return refreshMemory(button);
  await withBusy(button, 'Searching…', async () => {
    const result = await request(`/api/memory/search?q=${encodeURIComponent(query)}`);
    $('memoryMode').textContent = result.method === 'local_embeddings' ? 'Local semantic search' : 'Keyword search';
    renderMemory(result.items || []);
  });
}

async function addMemory(button) {
  const category = $('memoryCategory').value.trim();
  const content = $('memoryContent').value.trim();
  if (!category || !content) return toast('Add both a category and memory before saving.');
  await withBusy(button, 'Saving…', async () => {
    await request('/api/memory', { method: 'POST', body: JSON.stringify({ category, content }) });
    $('memoryCategory').value = '';
    $('memoryContent').value = '';
    await refresh();
    toast('Memory saved');
  });
}

async function editMemory(item, button) {
  if (!item) return;
  const category = prompt('Memory category', item.category);
  if (category === null) return;
  const content = prompt('Memory content', item.content);
  if (content === null) return;
  if (!category.trim() || !content.trim()) return toast('Category and memory content cannot be empty.');
  await withBusy(button, 'Saving…', async () => {
    await request(`/api/memory/${item.id}`, { method: 'PUT', body: JSON.stringify({ category: category.trim(), content: content.trim() }) });
    await refresh();
    toast('Memory updated');
  });
}

async function deleteMemory(id, button) {
  if (!confirm(`Delete memory #${id}? This cannot be undone.`)) return;
  await withBusy(button, 'Deleting…', async () => {
    await request(`/api/memory/${id}`, { method: 'DELETE' });
    await refresh();
    toast('Memory deleted');
  });
}

async function submitTask(button) {
  const action = $('action').value.trim();
  if (!action) return toast('Enter a task action first.');
  await withBusy(button, 'Adding…', async () => {
    await request('/api/tasks', { method: 'POST', body: JSON.stringify({ action, payload: {} }) });
    await refresh();
    toast('Task queued');
  });
}

async function decide(id, approve, button) {
  await withBusy(button, approve ? 'Approving…' : 'Rejecting…', async () => {
    await request(`/api/tasks/${id}/decision`, { method: 'POST', body: JSON.stringify({ approve, actor: 'dashboard-user' }) });
    await refresh();
    toast(approve ? 'Approval recorded' : 'Action rejected');
  });
}

async function toggleSafe(button) {
  await withBusy(button, 'Updating…', async () => {
    const status = dataCache.status || await request('/api/status');
    await request('/api/safe-mode', { method: 'POST', body: JSON.stringify({ enabled: !status.safe_mode }) });
    await refresh();
    toast(`Safe mode ${!status.safe_mode ? 'enabled' : 'disabled'}`);
  });
}

async function toggleHandover(button) {
  await withBusy(button, 'Updating…', async () => {
    const status = dataCache.status || await request('/api/status');
    await request('/api/handover', { method: 'POST', body: JSON.stringify({ enabled: !status.handover_mode }) });
    await refresh();
    toast(`Handover ${!status.handover_mode ? 'enabled' : 'disabled'}`);
  });
}

async function createCampaign(button) {
  const channel = $('channel').value.trim();
  const content = $('content').value.trim();
  if (!channel || !content) return toast('Add both a channel and campaign idea first.');
  await withBusy(button, 'Saving…', async () => {
    await request('/api/campaigns', { method: 'POST', body: JSON.stringify({ channel, content }) });
    $('channel').value = '';
    $('content').value = '';
    await refresh();
    toast('Campaign idea saved');
  });
}

async function mockMessage(button) {
  const subject = $('subject').value.trim();
  const body = $('body').value.trim();
  if (!subject || !body) return toast('Add both a subject and message text first.');
  await withBusy(button, 'Adding…', async () => {
    await request('/api/messages/mock-inbound', { method: 'POST', body: JSON.stringify({ subject, body }) });
    $('subject').value = '';
    $('body').value = '';
    await refresh();
    toast('Mock message added');
  });
}

document.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && document.activeElement === $('token')) saveToken($('token').nextElementSibling);
  if (event.key === 'Enter' && document.activeElement === $('memoryQuery')) searchMemory($('memoryQuery').nextElementSibling);
  if (event.key === 'Enter' && document.activeElement === $('action')) submitTask($('action').nextElementSibling);
});

function updateActiveNavigation() {
  const target = window.location.hash || '#overview';
  document.querySelectorAll('.sidebar nav a').forEach((link) => {
    const active = link.getAttribute('href') === target;
    link.classList.toggle('active', active);
    if (active) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
}

window.addEventListener('hashchange', updateActiveNavigation);
updateActiveNavigation();
if (sessionStorage.getItem('dt-token')) refresh().catch((error) => {
  showLocked();
  toast(error.message);
});

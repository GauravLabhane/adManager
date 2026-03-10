(function () {
  const params = new URLSearchParams(window.location.search);
  const API_BASE = params.get('api') || 'http://localhost:8000';

  const $ = (id) => document.getElementById(id);
  let currentClientId = null;
  let currentClient = null;
  let clientName = '';
  let isClientEntry = false; // true if user landed on #/client/xxx (client link)

  function parseHash() {
    const hash = window.location.hash.slice(1) || '/';
    const parts = hash.split('/').filter(Boolean);
    if (parts[0] === 'client' && parts[1]) {
      return { view: 'client', clientId: parts[1] };
    }
    return { view: 'clients' };
  }

  function showMsg(text, isError) {
    const container = $('msg-container');
    container.innerHTML = '';
    const p = document.createElement('p');
    p.className = 'msg ' + (isError ? 'error' : 'success');
    p.textContent = text;
    container.appendChild(p);
  }

  async function api(path, options = {}) {
    const url = API_BASE + path;
    const res = await fetch(url, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...options.headers },
    });
    const text = await res.text();
    if (!res.ok) {
      let detail = text;
      try {
        const j = JSON.parse(text);
        detail = j.detail || (Array.isArray(j.detail) ? j.detail.map(d => d.msg || d).join(', ') : text);
      } catch (_) {}
      throw new Error(detail);
    }
    if (!text) return null;
    try {
      return JSON.parse(text);
    } catch (_) {
      return text;
    }
  }

  function escapeHtml(s) {
    const div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  }

  // ---- Partner Meta status (header)
  async function refreshPartnerStatus() {
    const el = $('partner-meta-status');
    const link = $('connect-partner-meta');
    try {
      const data = await api('/api/auth/meta/status');
      el.textContent = data.connected ? 'Partner Meta: Connected' : 'Partner Meta: Not connected';
      el.className = 'meta-status ' + (data.connected ? 'connected' : '');
      if (data.connected) {
        link.classList.add('hidden');
        link.href = '#';
      } else {
        link.classList.remove('hidden');
        link.href = API_BASE + '/api/auth/meta?redirect=true';
      }
    } catch (_) {
      el.textContent = 'Partner Meta: —';
      link.classList.remove('hidden');
      link.href = API_BASE + '/api/auth/meta?redirect=true';
    }
  }


  // ---- Views
  function showViewClients() {
    $('view-clients').classList.remove('hidden');
    $('view-client').classList.add('hidden');
    $('back-to-clients').classList.add('hidden');
    loadClientsList();
    refreshPartnerStatus();
  }

  function showViewClient(clientId, fromNavigation) {
    if (!fromNavigation) isClientEntry = true;
    currentClientId = clientId;
    $('view-clients').classList.add('hidden');
    $('view-client').classList.remove('hidden');
    $('back-to-clients').classList.remove('hidden');
    if (isClientEntry) $('back-to-clients').classList.add('hidden');
    loadClientView(clientId);
    refreshPartnerStatus();
  }

  function route() {
    const { view, clientId } = parseHash();
    if (view === 'client' && clientId) {
      showViewClient(clientId, true);
    } else {
      showViewClients();
    }
  }

  window.addEventListener('hashchange', route);

  // ---- Client list (admin)
  function onboardingBadges(c) {
    const ad = c.ad_account_id ? 'Y' : 'N';
    const page = c.page_id ? 'Y' : 'N';
    const pixel = c.pixel_id ? 'Y' : 'N';
    const web = c.website_url ? 'Y' : 'N';
    return `Ad: ${ad} · Page: ${page} · Pixel: ${pixel} · Web: ${web}`;
  }

  async function loadClientsList() {
    const wrap = $('clients-list-wrap');
    try {
      const list = await api('/api/clients');
      if (!list || list.length === 0) {
        wrap.innerHTML = '<p>No clients yet. Add one above.</p>';
        return;
      }
      const table = document.createElement('table');
      table.innerHTML = '<thead><tr><th>Name</th><th>Email</th><th>Onboarding</th><th></th></tr></thead><tbody></tbody>';
      const tbody = table.querySelector('tbody');
      list.forEach((c) => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td>${escapeHtml(c.name)}</td>
          <td>${escapeHtml(c.email)}</td>
          <td class="onboarding-badges">${escapeHtml(onboardingBadges(c))}</td>
          <td><a href="#/client/${c.id}" class="btn btn-sm btn-primary">View</a></td>
        `;
        tbody.appendChild(tr);
      });
      wrap.innerHTML = '';
      wrap.appendChild(table);
    } catch (e) {
      wrap.innerHTML = '<p class="msg error">' + escapeHtml(e.message) + '</p>';
    }
  }

  $('add-client').addEventListener('click', async () => {
    const name = $('client-name').value.trim();
    const email = $('client-email').value.trim();
    const website_url = $('client-website-url').value.trim() || undefined;
    if (!name || !email) {
      showMsg('Name and email required', true);
      return;
    }
    try {
      await api('/api/clients', { method: 'POST', body: JSON.stringify({ name, email, website_url }) });
      $('client-name').value = '';
      $('client-email').value = '';
      $('client-website-url').value = '';
      loadClientsList();
      showMsg('Client added.', false);
    } catch (e) {
      showMsg(e.message, true);
    }
  });

  // ---- Client view
  function updateOnboardingChecklist(client) {
    const parts = [];
    parts.push(client.ad_account_id ? 'Ad account ✓' : 'Ad account —');
    parts.push(client.page_id ? 'Page ✓' : 'Page —');
    parts.push(client.pixel_id ? 'Pixel ✓' : 'Pixel —');
    parts.push(client.website_url ? 'Website ✓' : 'Website —');
    $('onboarding-checklist').textContent = parts.join(' · ');
  }

  async function loadClientView(clientId) {
    try {
      currentClient = await api('/api/clients/' + clientId);
      clientName = currentClient.name || 'Client';
    } catch (_) {
      currentClient = null;
      clientName = 'Client';
    }
    $('client-view-breadcrumb').innerHTML = '<a href="#/">Clients</a> &rarr; ' + escapeHtml(clientName);

    const statusEl = $('client-meta-status');
    try {
      const data = await api('/api/auth/meta/status?client_id=' + encodeURIComponent(clientId));
      statusEl.textContent = data.connected ? 'Connected as ' + (data.meta_name || data.meta_user_id || 'Facebook') : 'Not connected';
      statusEl.className = 'meta-status ' + (data.connected ? 'connected' : '');
    } catch (_) {
      statusEl.textContent = 'Could not check status';
    }

    $('connect-fb-client').onclick = () => {
      window.location.href = API_BASE + '/api/auth/meta?redirect=true&client_id=' + encodeURIComponent(clientId);
    };

    $('copy-oauth-url').onclick = async () => {
      try {
        const res = await api('/api/auth/meta?client_id=' + encodeURIComponent(clientId));
        const url = res && res.redirect_url ? res.redirect_url : (API_BASE + '/api/auth/meta?redirect=true&client_id=' + encodeURIComponent(clientId));
        await navigator.clipboard.writeText(url);
        showMsg('OAuth link copied to clipboard.', false);
      } catch (e) {
        showMsg(e.message || 'Could not get OAuth URL.', true);
      }
    };

    if (currentClient) {
      updateOnboardingChecklist(currentClient);
      $('client-website-url-edit').value = currentClient.website_url || '';
      $('ad-account-status').textContent = currentClient.ad_account_id ? 'Created' : '';
      $('page-status').textContent = currentClient.page_id ? 'Linked' : '';
      $('pixel-status').textContent = currentClient.pixel_id ? 'Created' : '';
      $('pages-select').classList.add('hidden');
      $('link-page').classList.add('hidden');
      $('pages-select').innerHTML = '<option value="">Select a page…</option>';
    }

    loadCampaignsForClient(clientId);
    loadAnalyticsForClient(clientId);
    updateConversionSnippet(clientId);
    setupOnboardingHandlers();
  }

  function updateConversionSnippet(clientId) {
    const base = API_BASE.replace(/\/$/, '');
    $('conversion-redirect-url').textContent = base + '/r/{campaign_id}?fbclid=...';
    $('conversion-api-snippet').textContent = 'POST ' + base + '/api/conversion\nBody: { "fbclid": "<from query/cookie>", "event": "Lead", "email": "..." }';
  }

  function setupOnboardingHandlers() {
    if (!currentClientId) return;
    $('create-ad-account').onclick = async () => {
      try {
        const res = await api('/api/clients/' + currentClientId + '/ad-account', { method: 'POST' });
        showMsg(res.message || 'Ad account created.', false);
        currentClient = await api('/api/clients/' + currentClientId);
        updateOnboardingChecklist(currentClient);
        $('ad-account-status').textContent = 'Created';
      } catch (e) {
        showMsg(e.message, true);
      }
    };
    $('fetch-pages').onclick = async () => {
      try {
        const pages = await api('/api/clients/' + currentClientId + '/meta/pages');
        const sel = $('pages-select');
        sel.innerHTML = '<option value="">Select a page…</option>';
        (pages || []).forEach((p) => {
          const opt = document.createElement('option');
          opt.value = p.id;
          opt.textContent = p.name || p.id;
          sel.appendChild(opt);
        });
        sel.classList.remove('hidden');
        $('link-page').classList.remove('hidden');
        if (pages && pages.length === 0) showMsg('No pages found. Connect Facebook first.', true);
      } catch (e) {
        showMsg(e.message, true);
      }
    };
    $('link-page').onclick = async () => {
      const pageId = $('pages-select').value;
      if (!pageId) {
        showMsg('Select a page first.', true);
        return;
      }
      try {
        await api('/api/clients/' + currentClientId + '/connect-page', { method: 'POST', body: JSON.stringify({ page_id: pageId }) });
        showMsg('Page linked.', false);
        currentClient = await api('/api/clients/' + currentClientId);
        updateOnboardingChecklist(currentClient);
        $('page-status').textContent = 'Linked';
      } catch (e) {
        showMsg(e.message, true);
      }
    };
    $('create-pixel').onclick = async () => {
      try {
        const res = await api('/api/clients/' + currentClientId + '/pixel', { method: 'POST' });
        showMsg(res.message || 'Pixel created.', false);
        currentClient = await api('/api/clients/' + currentClientId);
        updateOnboardingChecklist(currentClient);
        $('pixel-status').textContent = 'Created';
      } catch (e) {
        showMsg(e.message, true);
      }
    };
    $('save-website-url').onclick = async () => {
      const website_url = $('client-website-url-edit').value.trim() || null;
      try {
        await api('/api/clients/' + currentClientId, { method: 'PATCH', body: JSON.stringify({ website_url }) });
        showMsg('Website URL saved.', false);
        currentClient = await api('/api/clients/' + currentClientId);
        updateOnboardingChecklist(currentClient);
      } catch (e) {
        showMsg(e.message, true);
      }
    };
  }

  function isDraft(s) {
    return (s || '').toLowerCase() === 'draft';
  }
  function isActive(s) {
    return (s || '').toLowerCase() === 'active';
  }
  function isPaused(s) {
    return (s || '').toLowerCase() === 'paused';
  }

  async function loadCampaignsForClient(clientId) {
    const wrap = $('campaigns-list');
    try {
      const campaigns = await api('/api/clients/' + clientId + '/campaigns');
      if (!campaigns || campaigns.length === 0) {
        wrap.innerHTML = '<p>No campaigns yet. Create one above.</p>';
        return;
      }
      const ul = document.createElement('ul');
      campaigns.forEach((c) => {
        const status = (c.status || '').toUpperCase();
        const li = document.createElement('li');
        li.innerHTML = `
          <span class="campaign-name">${escapeHtml(c.name)}</span>
          <span class="campaign-status campaign-status-${(c.status || '').toLowerCase()}">${escapeHtml(status)}</span>
          ${isDraft(c.status) ? `<button type="button" class="btn btn-primary btn-sm" data-publish="${c.id}">Publish</button>` : ''}
          ${isActive(c.status) ? `<button type="button" class="btn btn-sm" data-pause="${c.id}">Pause</button>` : ''}
          ${isPaused(c.status) ? `<button type="button" class="btn btn-sm" data-resume="${c.id}">Resume</button>` : ''}
        `;
        ul.appendChild(li);
      });
      wrap.innerHTML = '';
      wrap.appendChild(ul);
      wrap.querySelectorAll('[data-publish]').forEach((btn) => btn.addEventListener('click', () => publishCampaign(btn.dataset.publish)));
      wrap.querySelectorAll('[data-pause]').forEach((btn) => btn.addEventListener('click', () => pauseCampaign(btn.dataset.pause)));
      wrap.querySelectorAll('[data-resume]').forEach((btn) => btn.addEventListener('click', () => resumeCampaign(btn.dataset.resume)));
    } catch (e) {
      wrap.innerHTML = '<p class="msg error">' + escapeHtml(e.message) + '</p>';
    }
  }

  async function publishCampaign(id) {
    try {
      await api('/api/campaigns/' + id + '/publish', { method: 'POST' });
      if (currentClientId) loadCampaignsForClient(currentClientId);
      showMsg('Campaign published.', false);
    } catch (e) {
      showMsg(e.message, true);
    }
  }

  async function pauseCampaign(id) {
    try {
      await api('/api/campaigns/' + id + '/pause', { method: 'POST' });
      if (currentClientId) loadCampaignsForClient(currentClientId);
    } catch (e) {
      showMsg(e.message, true);
    }
  }

  async function resumeCampaign(id) {
    try {
      await api('/api/campaigns/' + id + '/resume', { method: 'POST' });
      if (currentClientId) loadCampaignsForClient(currentClientId);
    } catch (e) {
      showMsg(e.message, true);
    }
  }

  $('create-draft').addEventListener('click', async () => {
    if (!currentClientId) return;
    const name = $('campaign-name').value.trim();
    const objective = $('campaign-objective').value;
    const budget = parseFloat($('campaign-budget').value) || 10;
    const title = $('creative-title').value.trim();
    const body = $('creative-body').value.trim();
    const destinationUrl = $('creative-url').value.trim() || (currentClient && currentClient.website_url) || 'https://placeholder.local';
    if (!name || !title || !body) {
      showMsg('Campaign name, ad title and body required.', true);
      return;
    }
    try {
      await api('/api/campaigns/drafts', {
        method: 'POST',
        body: JSON.stringify({
          client_id: currentClientId,
          name,
          objective,
          budget,
          adsets: [{ budget, targeting: null }],
          creatives: [{ title, body, destination_url: destinationUrl }],
          ads: [{}],
        }),
      });
      loadCampaignsForClient(currentClientId);
      showMsg('Draft created.', false);
    } catch (e) {
      showMsg(e.message, true);
    }
  });

  async function loadAnalyticsForClient(clientId) {
    const wrap = $('analytics-table-wrap');
    wrap.innerHTML = '';
    try {
      const [insights, campaigns] = await Promise.all([
        api('/api/clients/' + clientId + '/insights'),
        api('/api/clients/' + clientId + '/campaigns'),
      ]);
      const nameByMetaId = {};
      (campaigns || []).forEach((c) => { if (c.meta_campaign_id) nameByMetaId[c.meta_campaign_id] = c.name; });
      if (!insights || insights.length === 0) {
        wrap.innerHTML = '<p>No analytics for this client yet.</p>';
        return;
      }
      const table = document.createElement('table');
      table.innerHTML = `
        <thead><tr>
          <th>Campaign</th><th>Impressions</th><th>Clicks</th><th>Spend</th><th>CTR</th><th>CPC</th><th>Conversions</th><th>CPA</th><th>ROAS</th><th>Last synced</th>
        </tr></thead>
        <tbody></tbody>
      `;
      const tbody = table.querySelector('tbody');
      insights.forEach((r) => {
        const tr = document.createElement('tr');
        const name = nameByMetaId[r.meta_campaign_id] || r.meta_campaign_id;
        const conversions = r.conversions != null ? Number(r.conversions) : 0;
        const cpa = r.cpa != null ? '$' + Number(r.cpa).toFixed(2) : '—';
        const roas = r.roas != null ? (Number(r.roas).toFixed(2) + 'x') : '—';
        tr.innerHTML = `
          <td>${escapeHtml(name)}</td>
          <td>${Number(r.impressions).toLocaleString()}</td>
          <td>${Number(r.clicks).toLocaleString()}</td>
          <td>$${Number(r.spend).toFixed(2)}</td>
          <td>${Number(r.ctr).toFixed(2)}%</td>
          <td>$${Number(r.cpc).toFixed(2)}</td>
          <td>${conversions.toLocaleString()}</td>
          <td>${cpa}</td>
          <td>${roas}</td>
          <td>${escapeHtml(r.synced_at || '')}</td>
        `;
        tbody.appendChild(tr);
      });
      wrap.appendChild(table);
    } catch (e) {
      wrap.innerHTML = '<p class="msg error">' + escapeHtml(e.message) + '</p>';
    }
  }

  $('refresh-analytics').addEventListener('click', () => {
    if (currentClientId) loadAnalyticsForClient(currentClientId);
  });

  // ---- Init: after OAuth callback, redirect to client view if client_id in URL
  const metaConnected = params.get('meta_connected') === '1';
  const callbackClientId = params.get('client_id');
  if (metaConnected && callbackClientId && !window.location.hash) {
    const apiParam = params.get('api');
    const qs = apiParam ? '?api=' + encodeURIComponent(apiParam) : '';
    window.location.replace(window.location.pathname + qs + '#/client/' + callbackClientId);
    return;
  }
  if (metaConnected) {
    showMsg('Facebook connected.', false);
  }

  const initial = parseHash();
  if (initial.view === 'client' && initial.clientId) {
    isClientEntry = true;
  }
  route();
})();

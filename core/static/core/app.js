document.addEventListener('DOMContentLoaded', function () {
  // Auto-dismiss messages
  document.querySelectorAll('.message').forEach(function (msg) {
    msg.style.transition = 'opacity .35s ease, transform .35s ease';
    setTimeout(function () {
      msg.style.opacity = '0';
      msg.style.transform = 'translateY(-6px)';
      setTimeout(function () { msg.remove(); }, 350);
    }, 3800);
  });

  // Animate KPI numbers
  document.querySelectorAll('.kpi-value').forEach(function (el) {
    const raw = (el.textContent || '').trim().replace(/,/g, '');
    const target = Number(raw);
    if (!Number.isFinite(target) || target < 0 || raw === '') return;
    const duration = 800;
    const start = performance.now();
    el.textContent = '0';
    function tick(now) {
      const p = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(target * eased).toLocaleString();
      if (p < 1) requestAnimationFrame(tick);
      else el.textContent = target.toLocaleString();
    }
    requestAnimationFrame(tick);
  });

  // Animate status bars
  document.querySelectorAll('.bar-fill').forEach(function (bar) {
    const target = bar.style.width || '0%';
    bar.style.width = '0%';
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { bar.style.width = target; });
    });
  });

  // Make table rows with links clickable
  document.querySelectorAll('.data-table tbody tr').forEach(function (row) {
    const link = row.querySelector('a.btn, a.status-link, td a[href]');
    if (!link) return;
    row.classList.add('row-clickable');
    row.tabIndex = 0;
    row.addEventListener('click', function (e) {
      if (e.target.closest('a, button, input, select, textarea, label, details, summary')) return;
      link.click();
    });
    row.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') {
        if (e.target.closest('a, button, input, select, textarea')) return;
        e.preventDefault();
        link.click();
      }
    });
  });

  // Live client-side search for tables (instant feedback)
  document.querySelectorAll('.filters-form').forEach(function (form) {
    const input = form.querySelector('input[type="search"], input[name="q"]');
    const table = form.closest('.panel')?.querySelector('.data-table tbody');
    if (!input || !table) return;
    const rows = Array.from(table.querySelectorAll('tr'));
    const meta = form.closest('.panel')?.querySelector('.results-meta strong');
    const originalCount = rows.filter(r => !r.querySelector('.empty-cell')).length;

    function apply() {
      const q = (input.value || '').trim().toLowerCase();
      let shown = 0;
      rows.forEach(function (row) {
        if (row.querySelector('.empty-cell')) { row.style.display = q ? 'none' : ''; return; }
        const text = row.textContent.toLowerCase();
        const match = !q || text.includes(q);
        row.style.display = match ? '' : 'none';
        if (match) shown++;
      });
      let noRow = table.querySelector('.no-results-row');
      if (q && shown === 0) {
        if (!noRow) {
          noRow = document.createElement('tr');
          noRow.className = 'no-results-row';
          const td = document.createElement('td');
          td.colSpan = 99;
          td.className = 'empty-cell';
          td.textContent = 'No matches for "' + input.value.trim() + '".';
          noRow.appendChild(td);
          table.appendChild(noRow);
        } else {
          noRow.querySelector('td').textContent = 'No matches for "' + input.value.trim() + '".';
          noRow.style.display = '';
        }
      } else if (noRow) {
        noRow.style.display = 'none';
      }
      if (meta) meta.textContent = String(q ? shown : originalCount);
    }
    input.addEventListener('input', apply);
  });

  // Sortable columns
  document.querySelectorAll('.data-table').forEach(function (table) {
    const headers = table.querySelectorAll('thead th');
    const tbody = table.querySelector('tbody');
    if (!tbody) return;
    headers.forEach(function (th, idx) {
      const label = (th.textContent || '').trim();
      if (!label || label.toLowerCase() === 'details' || label.toLowerCase() === 'action' || label === '') return;
      th.classList.add('is-sortable');
      th.title = 'Click to sort';
      th.addEventListener('click', function () {
        const rows = Array.from(tbody.querySelectorAll('tr')).filter(r => !r.querySelector('.empty-cell') && !r.classList.contains('no-results-row'));
        const dir = th.dataset.sortDir === 'asc' ? 'desc' : 'asc';
        headers.forEach(h => { h.dataset.sortDir = ''; h.classList.remove('sort-asc','sort-desc'); });
        th.dataset.sortDir = dir;
        th.classList.add(dir === 'asc' ? 'sort-asc' : 'sort-desc');
        rows.sort(function (a,b) {
          const av = (a.children[idx]?.textContent || '').trim().toLowerCase();
          const bv = (b.children[idx]?.textContent || '').trim().toLowerCase();
          const an = parseFloat(av.replace(/[^0-9.\-]/g,''));
          const bn = parseFloat(bv.replace(/[^0-9.\-]/g,''));
          let cmp;
          if (av !== '' && bv !== '' && !Number.isNaN(an) && !Number.isNaN(bn) && /^[0-9]/.test(av) && /^[0-9]/.test(bv)) cmp = an - bn;
          else cmp = av.localeCompare(bv, undefined, {numeric:true, sensitivity:'base'});
          return dir === 'asc' ? cmp : -cmp;
        });
        rows.forEach(r => tbody.appendChild(r));
      });
    });
  });

  // Flashlight hover glow (all interactive surfaces)
  const glowSelector = '.kpi-card, .panel, .status-row, .nav-link, .btn, .brand-mark, .data-table tbody tr.row-clickable, .table-wrap, .page-header, .empty-cell';
  document.querySelectorAll(glowSelector).forEach(function (el) {
    el.classList.add('glow-target');
    el.addEventListener('mousemove', function (e) {
      const r = el.getBoundingClientRect();
      el.style.setProperty('--mx', ((e.clientX - r.left) / r.width * 100).toFixed(1) + '%');
      el.style.setProperty('--my', ((e.clientY - r.top) / r.height * 100).toFixed(1) + '%');
    });
    el.addEventListener('mouseleave', function () {
      el.style.removeProperty('--mx');
      el.style.removeProperty('--my');
    });
  });

  // Reference filters + pagination (supports tables or card lists)
  function bindReferenceFilter(config) {
    const container = document.getElementById(config.containerId || config.tableId);
    if (!container) return;
    const isTable = container.tagName === 'TABLE';
    const items = Array.from(container.querySelectorAll(config.itemSelector || (isTable ? 'tbody tr' : '[data-filter-item]')))
      .filter(el => !el.querySelector('.empty-cell') && !el.classList.contains('empty-card'));
    const search = config.searchId ? document.getElementById(config.searchId) : null;
    const province = config.provinceId ? document.getElementById(config.provinceId) : null;
    const count = config.countId ? document.getElementById(config.countId) : null;
    const pageInfo = config.pageInfoId ? document.getElementById(config.pageInfoId) : null;
    const prevBtn = config.prevId ? document.getElementById(config.prevId) : null;
    const nextBtn = config.nextId ? document.getElementById(config.nextId) : null;
    const pageSize = config.pageSize || 10;
    let currentPage = 1;

    function getMatched() {
      const q = ((search && search.value) || '').trim().toLowerCase();
      const prov = ((province && province.value) || '').trim().toLowerCase();
      return items.filter(function (el) {
        const hay = (el.dataset.search || el.textContent || '').toLowerCase();
        const rowProv = (el.dataset.province || '').toLowerCase();
        return (!q || hay.includes(q)) && (!prov || rowProv === prov);
      });
    }

    function render() {
      const matched = getMatched();
      const totalPages = Math.max(1, Math.ceil(matched.length / pageSize));
      if (currentPage > totalPages) currentPage = totalPages;
      if (currentPage < 1) currentPage = 1;
      const start = (currentPage - 1) * pageSize;
      const end = start + pageSize;

      items.forEach(function (el) { el.style.display = 'none'; });
      matched.slice(start, end).forEach(function (el) { el.style.display = ''; });

      let noRow = container.querySelector('.no-results-row');
      if (matched.length === 0 && items.length) {
        if (!noRow) {
          if (isTable) {
            noRow = document.createElement('tr');
            noRow.className = 'no-results-row';
            const td = document.createElement('td');
            td.colSpan = 99;
            td.className = 'empty-cell';
            td.textContent = 'No matches found for the current filter.';
            noRow.appendChild(td);
            container.querySelector('tbody').appendChild(noRow);
          } else {
            noRow = document.createElement('div');
            noRow.className = 'no-results-row empty-card';
            noRow.textContent = 'No matches found for the current filter.';
            container.appendChild(noRow);
          }
        }
        noRow.style.display = '';
      } else if (noRow) {
        noRow.style.display = 'none';
      }

      if (count) count.textContent = String(matched.length);
      if (pageInfo) pageInfo.textContent = 'Page ' + (matched.length ? currentPage : 1) + ' of ' + totalPages;
      if (prevBtn) prevBtn.disabled = currentPage <= 1 || matched.length === 0;
      if (nextBtn) nextBtn.disabled = currentPage >= totalPages || matched.length === 0;
    }

    function resetAndRender() { currentPage = 1; render(); }
    if (search) search.addEventListener('input', resetAndRender);
    if (province) province.addEventListener('change', resetAndRender);
    if (prevBtn) prevBtn.addEventListener('click', function () { currentPage -= 1; render(); });
    if (nextBtn) nextBtn.addEventListener('click', function () { currentPage += 1; render(); });
    render();
  }
  bindReferenceFilter({ containerId: 'centersList', itemSelector: '.center-card', searchId: 'centerSearch', provinceId: 'centerProvince', countId: 'centerCount', pageInfoId: 'centersPageInfo', prevId: 'centersPrev', nextId: 'centersNext', pageSize: 12 });
  bindReferenceFilter({ containerId: 'feesList', itemSelector: '.fee-card', searchId: 'feeSearch', countId: 'feeCount', pageInfoId: 'feesPageInfo', prevId: 'feesPrev', nextId: 'feesNext', pageSize: 18 });

  // Page-wide flashlight (everywhere cursor goes)
  document.addEventListener('pointermove', function (e) {
    document.body.style.setProperty('--px', e.clientX + 'px');
    document.body.style.setProperty('--py', e.clientY + 'px');
    document.body.classList.add('cursor-glow-on');
  });
  document.addEventListener('pointerleave', function () {
    document.body.classList.remove('cursor-glow-on');
  });
});

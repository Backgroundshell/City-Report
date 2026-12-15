const I18n=window.CityReportI18n;
let state={};let filter='all';const $=s=>document.querySelector(s);const $$=s=>document.querySelectorAll(s);const esc=v=>String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const safeColor = value => /^#[0-9a-f]{6}$/i.test(value) ? value : '#2f80ed';
async function api(url,data,signal){const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json',...I18n.headers()},body:JSON.stringify(data),signal});if(response.status===401)window.location.replace('/login');return response}
async function load(){try{
    await I18n.ready;
    let response=await fetch('/api/overview',{headers:I18n.headers()});
    if(response.status===401){window.location.replace('/login'+location.hash);return}
    if(!response.ok)throw new Error(I18n.t("resident.could_not_load_reports"));
    state=await response.json();await I18n.syncUser(state.user);
    if(state.locale!==I18n.locale()){
        response=await fetch('/api/overview',{headers:I18n.headers()});
        if(!response.ok)throw new Error(I18n.t("resident.could_not_load_reports"));
        state=await response.json();
    }
    const categorySelect=$('#modal [name=category_id]');
    if(categorySelect)for(const option of categorySelect.options){const category=state.categories.find(item=>String(item.id)===option.value);if(category)option.textContent=categoryText(category);}
    render();renderAccount();renderRoute();document.body.dataset.locale=I18n.locale();document.body.classList.remove('auth-pending');
}catch(error){toast(error.message)}}
const statusText = report => report.status_label ?? report.status ?? '';
const categoryText = report => report.category_label ?? report.label ?? report.category_name ?? report.name ?? '';
function renderAccount() {
    window.renderWorkspace?.(state);
    const user = state.user;
    UnreadSummary.start(user);
    $('#profile-name').textContent = user.name;
    $('#profile-role').textContent = I18n.t(user.role==='Administrator'?'role.administrator':'role.resident');
    $('#profile-initials').textContent = user.name.split(/\s+/).map(part=>part[0]).slice(0,2).join('');
    $$('[data-role]').forEach(element => { element.hidden = element.dataset.role !== user.role; });
}
function renderOverviewStats() {
    const panel = $('#admin-stats');
    if (!panel || state.user?.role !== 'Administrator') return;
    const items = [
        ['Wszystkie zgłoszenia', state.reports.length, 'Pełny obraz spraw w mieście', 'M4 4h16v16H4z M8 8h8 M8 12h8 M8 16h4'],
        ['Nowe', state.reports.filter(report => report.status === 'Nowe').length, 'Oczekują na rozpatrzenie', 'M12 5v14 M5 12h14'],
        ['W toku', state.reports.filter(report => report.status === 'W toku').length, 'Prace w Twoim mieście', 'M12 8v4l3 2 M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0'],
        ['Rozwiązane', state.reports.filter(report => report.status === 'Rozwiązane').length, 'Zakończone sprawy', 'm6 12 4 4 8-8'],
        [I18n.t('status.rejected'),state.reports.filter(report=>report.status_code==='rejected').length,'Z uzasadnieniem dla mieszkańca','m6 6 12 12 M18 6 6 18'],
    ];
    panel.innerHTML = items.map(([label, count, description, path]) =>
        `<article class="overview-stat"><div><small>${label}</small><span class="stat-symbol" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${path}"/></svg></span></div><strong>${Number(count) || 0}</strong><p>${description}</p></article>`
    ).join('');
}
$('#logout').onclick=async()=>{const button=$('#logout');button.disabled=true;try{const response=await api('/api/logout',{});if(!response.ok&&response.status!==401)throw new Error(I18n.t("resident.could_not_sign_out_try_again"));window.location.replace('/login')}catch(error){toast(error.message);button.disabled=false}};
function render(){$('#recent').innerHTML=state.reports.filter(report=>report.user_id===state.user.id).map(card).join('')||'<p class="empty">'+esc(I18n.t('resident.you_have_no_reports_yet'))+'</p>';if($('#report-grid'))$('#report-grid').innerHTML=state.reports.filter(r=>(filter==='all'||r.status===filter)&&([r.title,r.address,r.category_name].join(' ').toLowerCase().includes(($('#search')?.value||'').toLowerCase()))).map(card).join('');renderAdminTable();$('#category-list').innerHTML=state.categories.map(c=>`<div class="category"><i style="background:${safeColor(c.color)}"></i>${esc(categoryText(c))}<small>${state.reports.filter(r=>r.category_id===c.id).length} zgłoszenia</small></div>`).join('');renderAudit()}
const auditLabels = {
    'system.initialized':'Utworzono dane demonstracyjne', 'system.fixtures_created':'Dodano zgłoszenia testowe AI',
    'system.reports_deleted':'Usunięto zgłoszenia', 'account.registered':'Utworzono konto mieszkańca',
    'report.created':'Utworzono zgłoszenie', 'report.status_changed':'Zmieniono status zgłoszenia',
    'report.priority_changed':'Zmieniono priorytet zgłoszenia', 'category.created':'Dodano kategorię',
    'city.case_created':'Utworzono sprawę miejską (demo)', 'city.message_created':'Zapisano wiadomość w sprawie miejskiej (demo)',
    'city.case_updated':'Zaktualizowano sprawę miejską (demo)', 'ai.chat_completed':'Zakończono działanie asystenta',
    'ai.photo_described':'Wygenerowano sugestię opisu zdjęcia',
};
function renderAudit() {
    const list = $('#audit-list');
    list.replaceChildren();
    for (const event of state.events || []) {
        const row = document.createElement('div');
        row.className = 'audit-row';
        row.dataset.eventCode = event.event_code || 'legacy';
        const kind = document.createElement('b');
        kind.textContent = event.event_type;
        const content = document.createElement('div');
        content.className = 'audit-content';
        const label = document.createElement('span');
        label.textContent = `#${event.id} ${auditLabels[event.event_code] || event.details}`;
        const actor = document.createElement('span');
        actor.className = 'audit-actor';
        actor.textContent = event.actor_kind === 'system' ? 'System' : event.actor_kind === 'user'
            ? `${event.actor_name || 'Usunięte konto'} (#${event.actor_ref})` : 'Archiwum — autor nieznany';
        const context = document.createElement('span');
        context.className = 'audit-context';
        const data = event.context || {};
        if (Number.isSafeInteger(data.report_id) && data.report_id > 0) {
            const link = document.createElement('a');
            link.href = '#/reports/' + data.report_id;
            link.textContent = 'Zgłoszenie #' + data.report_id;
            context.append(link);
        }
        const status = {new:'Nowe',open:'Otwarta',in_progress:'W toku',resolved:'Rozwiązane',rejected:I18n.t('status.rejected')};
        const values = [];
        if (data.case_id) values.push('Sprawa #' + data.case_id);
        if (data.report_status) values.push('Status: ' + (status[data.report_status] || data.report_status));
        if (data.case_status) values.push('Etap sprawy: ' + (status[data.case_status] || data.case_status));
        if (data.department) values.push('Służba: ' + ({roads:'Drogi i chodniki',lighting:'Oświetlenie',cleaning:'Porządek',greenery:'Zieleń'}[data.department] || data.department));
        if (data.priority) values.push('Priorytet: ' + reportPriorityLabel(data.priority));
        if (data.source) values.push(data.source === 'ai' ? 'Zatwierdzono z AI' : 'Zmiana ręczna');
        if (data.direction) values.push(data.direction === 'incoming' ? 'Odpowiedź służb (demo)' : 'Wiadomość do służb (demo)');
        if (data.category_id) values.push('Kategoria #' + data.category_id);
        if (data.account_id) values.push('Konto #' + data.account_id);
        if (data.mode) values.push('Tryb: ' + ({chat:'Rozmowa',map:'Mapa',prioritize:'Priorytety',similar:'Podobne zgłoszenia'}[data.mode] || data.mode));
        if (Number.isSafeInteger(data.report_count)) values.push('Liczba zgłoszeń: ' + data.report_count);
        if (data.attachment) values.push('Ze zdjęciem');
        if (values.length) context.append(document.createTextNode((context.childNodes.length ? ' · ' : '') + values.join(' · ')));
        const time = document.createElement('time');
        time.dateTime = event.created_at;
        time.title = event.created_at + ' (UTC)';
        const date = new Date(event.created_at);
        time.textContent = Number.isNaN(date.getTime()) ? event.created_at : I18n.date(date,{dateStyle:'short',timeStyle:'short'});
        content.append(label, actor, context);
        row.append(kind, content, time);
        list.append(row);
    }
}
let adminReportCollator = new Intl.Collator(I18n.locale(), {numeric: true, sensitivity: 'base'});
function sortedAdminReports(reports, order) {
    const [field, direction] = order.split('-');
    const statuses = {'Nowe': 0, 'W toku': 1, 'Rozwiązane': 2, 'Odrzucone':3};
    const sign = direction === 'asc' ? 1 : -1;
    return [...reports].sort((a, b) => {
        let comparison;
        switch (field) {
            case 'priority':
                comparison = chatPriorities[reportPriority(a.priority)].rank - chatPriorities[reportPriority(b.priority)].rank;
                break;
            case 'status':
                comparison = (statuses[a.status] ?? 99) - (statuses[b.status] ?? 99);
                break;
            case 'title':
            case 'category_name':
                comparison = adminReportCollator.compare(a[field] || '', b[field] || '');
                break;
            default:
                comparison = (Date.parse(a.created_at) || 0) - (Date.parse(b.created_at) || 0);
        }
        return sign * comparison || b.id - a.id;
    });
}
function renderAdminTable() {
    renderOverviewStats();
    window.renderWorkspace?.(state);
    const panel = $('#admin-table');
    if (state.user.role !== 'Administrator') {
        panel.replaceChildren();
        return;
    }
    const query = ($('#report-query')?.value || '').trim().toLocaleLowerCase(I18n.locale());
    const statusFilter = $('#report-status-filter')?.value || 'all';
    const matching = state.reports.filter(report =>
        (statusFilter === 'all' || report.status === statusFilter)
        && [report.id, report.title, report.address, report.category_name].join(' ').toLocaleLowerCase(I18n.locale()).includes(query)
    );
    const reports = sortedAdminReports(matching, $('#admin-sort').value);
    if ($('#report-result-count')) $('#report-result-count').textContent = matching.length + ' z ' + state.reports.length + ' zgłoszeń';
    panel.innerHTML = '<table><thead><tr><th>ID / Problem</th><th>Kategoria</th><th>Status</th><th>Priorytet</th></tr></thead><tbody>'
        + reports.map(r => `<tr><td><b><a class="report-link" href="#/reports/${r.id}">#${r.id} ${esc(r.title)}</a></b><small>${esc(r.address)}</small></td><td>${esc(categoryText(r))}</td><td></td><td></td></tr>`).join('')
        + '</tbody></table>';
    if (!reports.length) panel.innerHTML = '<p class="empty">Brak zgłoszeń spełniających wybrane kryteria.</p>';
    panel.querySelectorAll('tbody tr').forEach((row, index) => {
        ['Zgłoszenie', 'Kategoria', 'Status', 'Priorytet'].forEach((label, column) => {
            row.children[column].dataset.label = label;
        });
        row.children[2].append(createStatusEditor(reports[index]));
        row.children[3].append(createPriorityEditor(reports[index]));
    });
}
$('#admin-sort').addEventListener('change', renderAdminTable);
function createStatusEditor(report) {
    const select = document.createElement('select');
    select.className = 'status';
    select.dataset.id = report.id;
    select.setAttribute('aria-label', `Status zgłoszenia #${report.id}`);
    const statuses = ['Nowe', 'W toku', 'Rozwiązane', 'Odrzucone'];
    let saved = report.status;
    if (!statuses.includes(saved)) {
        const previous = new Option(saved || 'Brak danych', saved || '');
        previous.disabled = true;
        select.add(previous);
    }
    for (const [index, status] of statuses.entries()) {
        select.add(new Option(I18n.t('status.' + ['new','in_progress','resolved','rejected'][index]), status));
    }
    select.value = saved || '';
    select.onchange = async () => {
        if (select.disabled || select.value === saved) return;
        const next = select.value;
        if (next==='Odrzucone') { select.value=saved;openRejectionDialog(report);return; }
        select.disabled = true;
        try {
            const response = await api(`/api/reports/${report.id}/status`, {status:next,expected_status_version:report.status_version});
            const result=await response.json();
            if (!response.ok) throw new Error(result.error);
            saved = next;
            toast('Status zapisany');
            await load();
        } catch (error) {
            select.value = saved || '';
            toast(error.message || 'Nie udało się zapisać statusu. Spróbuj ponownie.');
        } finally {
            select.disabled = false;
        }
    };
    return select;
}
function openRejectionDialog(report) {
    const modal=$('#modal');
    $('#modal-body').innerHTML='<div class="modal-inner"><h2 id="modal-title"></h2><label><span id="rejection-reason-label"></span><textarea name="reason" id="rejection-reason" maxlength="2000" required></textarea></label><p id="rejection-feedback" role="status"></p><button class="primary submit" type="submit" id="rejection-save"></button></div>';
    $('#modal-title').textContent=I18n.t('rejection.title');
    $('#rejection-reason-label').textContent=I18n.t('rejection.reason');
    const button=$('#rejection-save');button.textContent=I18n.t('rejection.confirm');
    $('#modal-form').onsubmit=async event=>{
        event.preventDefault();if(button.disabled)return;
        button.disabled=true;$('#rejection-feedback').textContent='';
        try {
            const response=await api('/api/reports/'+report.id+'/status',{status:'rejected',reason:$('#rejection-reason').value,expected_status_version:report.status_version});
            const result=await response.json();
            if(!response.ok)throw new Error(result.error || I18n.t('rejection.failed'));
            modal.close();await load();
        } catch(error) { $('#rejection-feedback').textContent=error instanceof TypeError ? I18n.t('rejection.failed') : error.message; }
        finally {button.disabled=false;}
    };
    modal.showModal();$('#rejection-reason').focus();
}
function statusBadgeClass(status) {
    if (status === 'Odrzucone') return 'badge rejected';
    if (status === 'W toku') return 'badge progress';
    if (status === 'Rozwiązane') return 'badge done';
    return 'badge';
}
function reportPriority(value) { return Object.hasOwn(chatPriorities, value) ? value : 'medium'; }
function reportPriorityLabel(value) { return chatPriorities[reportPriority(value)].label; }
function createPriorityEditor(report) {
    const select = document.createElement('select');
    let saved = reportPriority(report.priority);
    select.className = 'priority-editor priority-' + saved;
    select.setAttribute('aria-label', 'Priorytet zgłoszenia #' + report.id);
    for (const [value, info] of Object.entries(chatPriorities)) select.add(new Option(info.label, value));
    select.value = saved;
    select.onchange = async () => {
        if (select.disabled || select.value === saved) return;
        const next = select.value;
        select.disabled = true;
        try {
            const response = await api('/api/reports/' + report.id + '/priority', {priority: next});
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || 'Nie udało się zapisać priorytetu.');
            saved = next;
            toast('Priorytet zapisany');
            await load();
        } catch (error) {
            select.value = saved;
            toast(error instanceof TypeError ? 'Nie można połączyć się z aplikacją.' : error.message);
        } finally { select.disabled = false; }
    };
    return select;
}
function card(r){const priority=reportPriority(r.priority);return `<article class="report-card"><div class="card-top"><span class="category-dot" style="background:${safeColor(r.category_color)}"></span><small>${esc(categoryText(r))}</small><span class="${statusBadgeClass(r.status)}">${esc(statusText(r))}</span></div><h3><a class="report-link report-card-link" href="#/reports/${r.id}">${esc(r.title||I18n.t('resident.report_number',{id:r.id}))}</a></h3><p>${esc(r.description)}</p><footer><span>⌖ ${esc(r.address)}</span>${state.user.role==='Administrator'?`<span class="priority-badge priority-${priority}">${esc(reportPriorityLabel(priority))}</span>`:''}<span>#${r.id}</span></footer></article>`}
const viewRoutes = {
    home:'/home', 'resident-reports':'/my-reports', admin:'/admin', 'admin-reports':'/admin/reports',
    'admin-map':'/admin/map', 'admin-audit':'/admin/audit', city:'/city', ai:'/ai',
};
const viewNames = new Proxy({}, {get:(_,name)=>({
    home:I18n.t('resident.dashboard'), 'resident-reports':I18n.t('resident.my_reports'), admin:I18n.t('resident.dashboard'), 'admin-reports':'Zgłoszenia',
    'admin-map':'Mapa miasta', 'admin-audit':'Dziennik operacji',
    ai:'Asystent AI', city:'Kontakt z miastem', detail:'Zgłoszenie',
})[name]});
function view(name) {
    if ((name.startsWith('admin') || ['ai','city'].includes(name))
            && state.user?.role !== 'Administrator') return;
    const changed = document.body.dataset.view !== name;
    $$('.view').forEach(element => element.classList.add('hidden'));
    $('#view-' + name).classList.remove('hidden');
    document.body.dataset.view = name;
    $('#crumb').textContent = viewNames[name];
    $('#title').textContent = name === 'home' ? I18n.t('resident.greeting',{name:state.user.name.split(' ')[0]}) : viewNames[name];
    const active = name === 'detail'
        ? previousSection || (state.user.role === 'Administrator' ? 'admin-reports' : 'home') : name;
    $$('nav [data-view]').forEach(button => {
        const selected = button.dataset.view === active;
        button.classList.toggle('active', selected);
        if (selected) button.setAttribute('aria-current', 'page');
        else button.removeAttribute('aria-current');
    });
    document.dispatchEvent(new CustomEvent('cityreport:viewchange', {detail:name}));
    if (name === 'admin') refreshGeminiStatus();
    if (changed) {
        window.scrollTo(0, 0);
        $('#title').tabIndex = -1;
        $('#title').focus({preventScroll:true});
    }
}
$$('[data-view]').forEach(button => button.onclick = () => { location.hash = viewRoutes[button.dataset.view]; });
$$('[data-action="new-report"]').forEach(button => button.onclick = reportModal);
$('#status-filter')?.addEventListener('change',event=>{filter=event.target.value;render()});
$('#search')?.addEventListener('input',render);
let geminiStatusRequest;
let geminiChecking = false;
function displayGeminiStatus(result) {
    const config = $('#gemini-config-status');
    config.textContent = result.configured
        ? 'Klucz Gemini jest skonfigurowany na serwerze. Sama konfiguracja nie potwierdza dostępności.'
        : 'Brak klucza Gemini na serwerze. Analiza zdjęć i asystent wymagają konfiguracji przez administratora wdrożenia.';
    config.dataset.state = result.configured ? 'configured' : 'missing';
    const availability = result.availability || (result.configured ? 'unchecked' : 'unconfigured');
    const status = $('#gemini-availability-status');
    status.dataset.state = availability;
    const messages = {
        unconfigured:'Dostępność: brak konfiguracji. Nie wysłano zapytania do Gemini.',
        unchecked:'Dostępność: nie sprawdzono. Użyj przycisku, aby wykonać krótkie zapytanie testowe.',
        available:'Ostatnie sprawdzenie: Gemini odpowiedziało poprawnie.',
        unavailable:'Ostatnie sprawdzenie: nie udało się potwierdzić dostępności Gemini.',
    };
    status.textContent = (messages[availability] || messages.unchecked)
        + (availability === 'unavailable' && result.message ? ' ' + result.message : '');
    const checked = $('#gemini-last-check');
    checked.hidden = !result.checked_at;
    checked.dateTime = result.checked_at || '';
    checked.textContent = result.checked_at ? 'Sprawdzono: ' + I18n.date(result.checked_at,{dateStyle:'short',timeStyle:'short'}) : '';
    checked.title = result.checked_at ? result.checked_at + ' (UTC)' : '';
    $('#gemini-check').disabled = geminiChecking || !result.configured;
}
async function refreshGeminiStatus() {
    if (state.user?.role !== 'Administrator') return;
    geminiStatusRequest?.abort();
    const request = new AbortController();
    geminiStatusRequest = request;
    try {
        const response = await fetch('/api/ai/status', {signal:request.signal});
        if (!response.ok) throw new Error();
        const result = await response.json();
        if (request.signal.aborted) return;
        if (!geminiChecking) displayGeminiStatus(result);
    } catch (error) {
        if (!request.signal.aborted && !geminiChecking) $('#gemini-availability-status').textContent = 'Nie udało się odczytać stanu Gemini. Odśwież stronę, aby spróbować ponownie.';
    }
}
$('#gemini-check').addEventListener('click', async () => {
    if (geminiChecking || state.user?.role !== 'Administrator') return;
    geminiChecking = true;
    geminiStatusRequest?.abort();
    const button = $('#gemini-check');
    button.disabled = true;
    button.textContent = 'Sprawdzanie…';
    button.setAttribute('aria-busy', 'true');
    const request = new AbortController();
    const timer = setTimeout(() => request.abort(), 20000);
    try {
        const response = await api('/api/ai/check', {}, request.signal);
        const result = await response.json();
        if (!response.ok) throw new Error(response.status === 429
            ? 'Sprawdzenie jest już wykonywane lub osiągnięto limit. Spróbuj ponownie za chwilę.'
            : 'Nie udało się wykonać sprawdzenia Gemini. Spróbuj ponownie.');
        geminiChecking = false;
        displayGeminiStatus(result);
    } catch (error) {
        $('#gemini-availability-status').textContent = error.name === 'AbortError'
            ? 'Minął czas oczekiwania na sprawdzenie. Odśwież stronę, aby odczytać ostatni wynik.' : error.message;
    } finally {
        clearTimeout(timer);
        geminiChecking = false;
        button.disabled = $('#gemini-config-status').dataset.state === 'missing';
        button.textContent = 'Sprawdź dostępność';
        button.removeAttribute('aria-busy');
    }
});
function toast(t){let e=$('#toast');e.textContent=t;e.classList.add('show');setTimeout(()=>e.classList.remove('show'),2500)}
let detailRequest;
let previousSection;
let previousResidentRoute;
function renderRoute() {
    if (!state.user) return;
    detailRequest?.abort();
    const route = location.hash.slice(1);
    const residentRoute = /^\/my-reports(?:\?[^#]*)?$/.test(route) && state.user.role==='Mieszkaniec';
    if (!residentRoute) window.ResidentReports?.cancel();
    const cityRoute = /^\/city(?:\/([1-9]\d{0,18}))?$/.exec(route);
    if (!cityRoute) cancelCityView();
    const match = /^\/reports\/([1-9]\d{0,18})(?:\/(history))?$/.exec(route);
    if (match) {
        detailRequest = new AbortController();
        showReport(match[1], detailRequest.signal,!!match[2]);
        return;
    }
    const admin = state.user.role === 'Administrator';
    previousSection = admin
        ? cityRoute ? 'city' : Object.keys(viewRoutes).find(name => name !== 'home' && viewRoutes[name] === route) || 'admin'
        : residentRoute ? 'resident-reports' : 'home';
    if ((!cityRoute || !admin) && !residentRoute) {
        const canonical = viewRoutes[previousSection];
        if (route !== canonical) history.replaceState(null, '', '#' + canonical);
    }
    view(previousSection);
    if (residentRoute) {
        previousResidentRoute=location.hash;
        window.ResidentReports?.render();
    }
    if (previousSection === 'admin-map') renderAdminMap(state.reports);
    if (previousSection === 'city') renderCityView(cityRoute[1] || null);
    document.title = viewNames[previousSection] + ' — CityReport';
}
async function showReport(id, signal, focusHistory=false) {
    view('detail');
    window.scrollTo(0, 0);
    const label = I18n.t('resident.report_number',{id});
    $('#crumb').textContent = label;
    $('#title').textContent = label;
    document.title = label + ' — CityReport';
    const back = $('#detail-back');
    const origin = previousSection || (state.user.role === 'Administrator' ? 'admin-reports' : 'resident-reports');
    back.href = origin==='resident-reports' ? previousResidentRoute || '#/my-reports' : '#' + viewRoutes[origin];
    back.textContent = '← ' + viewNames[origin];
    const body = $('#detail-body');
    const feedback = $('#detail-feedback');
    const image = $('#detail-image');
    body.hidden = true;
    image.hidden = true;
    image.removeAttribute('src');
    feedback.textContent = I18n.t("resident.loading_report");
    try {
        const response = await fetch('/api/reports/' + id, {signal,headers:I18n.headers()});
        if (response.status === 401) { location.replace('/login' + location.hash); return; }
        if (!response.ok) throw new Error(response.status === 404 ? I18n.t("resident.report_not_found") : I18n.t("resident.could_not_load_this_report"));
        const report = await response.json();
        if (signal.aborted) return;
        $('#title').textContent = report.title || label;
        document.title = (report.title || label) + ' — CityReport';
        const admin = state.user.role === 'Administrator';
        $('#detail-meta').textContent = admin
            ? [categoryText(report), report.author_name].filter(Boolean).join(' · ')
            : categoryText(report);
        const status = $('#detail-status-value');
        if (admin) {
            status.replaceChildren(createStatusEditor(report));
            status.className = '';
        } else {
            status.textContent = statusText(report) || I18n.t("resident.no_data");
            status.className = statusBadgeClass(report.status);
        }
        $('#detail-address').textContent = report.address || I18n.t("resident.no_address_provided");
        $('#detail-priority').hidden = !admin;
        const priority = $('#detail-priority-value');
        priority.className = '';
        priority.replaceChildren(...(admin ? [createPriorityEditor(report)] : []));
        const priorityInfo = $('#detail-priority-info');
        priorityInfo.hidden = !admin;
        priorityInfo.textContent = admin ? (report.priority_source === 'ai' ? 'Zapisany z AI: ' + (report.priority_reason || '')
            : report.priority_source === 'manual' ? 'Priorytet ustawiony ręcznie.' : 'Domyślny priorytet nowego zgłoszenia.') : '';
        const priorityAI = $('#detail-ai-priority');
        priorityAI.hidden = !admin;
        priorityAI.onclick = admin ? () => {
            location.hash = '/ai';
            sendChat('Zaproponuj priorytet dla zgłoszenia #' + report.id + ' i uzasadnij swoją ocenę.', 'prioritize', [report.id]);
        } : null;
        const mapLink = $('#detail-map-link');
        mapLink.hidden = !hasReportPoint(report);
        mapLink.onclick = mapLink.hidden ? null : () => openReportLocation(report);
        const cityLink = $('#detail-city-link');
        cityLink.hidden = !admin;
        cityLink.onclick = admin ? () => openCityComposer(report) : null;
        $('#detail-description').textContent = report.description || I18n.t("resident.no_description_provided");
        const source = $('#detail-source');
        source.hidden = !admin;
        if (admin) {
            source.className = ['ai','ai_edited'].includes(report.description_source) ? 'ai-source' : '';
            source.textContent = {ai:'Opis wygenerowany przez AI', ai_edited:'Opis AI po edycji zgłaszającego',
                manual:'Opis zgłaszającego'}[report.description_source] || 'Źródło opisu nieznane';
        } else {
            source.textContent = '';
        }
        const photoMessage = $('#detail-no-photo');
        photoMessage.textContent = report.photo_data ? I18n.t("resident.could_not_display_the_photo") : I18n.t("resident.no_photo_attached");
        photoMessage.hidden = false;
        if (/^data:image\/[a-z0-9.+-]+;base64,/i.test(report.photo_data || '')) {
            image.onerror = () => { image.hidden = true; photoMessage.hidden = false; };
            image.src = report.photo_data;
            image.hidden = false;
            photoMessage.hidden = true;
        }
        openReportHistory(id, signal, focusHistory);
        window.ReportConversation.open(report,state.user,signal,load);
        feedback.textContent = '';
        body.hidden = false;
    } catch (error) {
        if (!signal.aborted) feedback.textContent = error instanceof TypeError ? I18n.t("resident.cannot_connect_to_the_application") : error.message;
    }
}
window.addEventListener('hashchange', renderRoute);
function openReportHistory(id, signal, focusHistory=false) {
    const list = $('#report-history-list');
    const feedback = $('#report-history-feedback');
    const more = $('#report-history-more');
    list.replaceChildren();
    const receipts=ReportReadReceipts.observe(id,signal,state.user);
    more.hidden = true;
    let cursor = null, loading = false;
    const statusLabels = Object.fromEntries(['new','in_progress','resolved','rejected'].map(code=>[code,I18n.t('status.'+code)]));
    statusLabels.legacy="Status archiwalny";
    const messageLabels = Object.fromEntries(['message','progress','work_planned','work_completed','repair_confirmed','rejection_explanation','information_request']
        .map(code=>[code,I18n.t('conversation.type.'+code)]));
    async function nextPage() {
        if (loading || signal.aborted) return;
        loading = true;
        more.disabled = true;
        feedback.textContent = I18n.t("resident.loading_history");
        try {
            const response = await fetch('/api/reports/'+id+'/history?limit=50'+(cursor ? '&after='+cursor : ''),{signal,headers:I18n.headers()});
            if (response.status === 401) { location.replace('/login'+location.hash); return; }
            if (!response.ok) throw new Error(I18n.t("resident.could_not_load_report_history_try_again"));
            const result = await response.json();
            if (signal.aborted) return;
            for (const event of result.events) {
                const item = document.createElement('li');
                item.className = 'report-history-event';
                item.dataset.eventId = event.id;
                item.dataset.eventType = event.event_type;
                const heading = document.createElement('strong');
                heading.textContent = event.event_type === 'baseline' ? I18n.t("resident.state_when_history_was_enabled")
                    : event.event_type === 'created' ? I18n.t("resident.report_created")
                    : event.event_type === 'status_changed' ? I18n.t("resident.status_changed")
                    : messageLabels[event.message_type] || I18n.t("resident.message");
                const actor = document.createElement('span');
                actor.className = 'report-history-actor';
                const role = {administrator:I18n.t('role.administrator'),resident:I18n.t('role.resident'),system:I18n.t("resident.system"),legacy:I18n.t("resident.archive")}[event.actor_role] || '';
                actor.textContent = event.actor_ref ? `${event.actor_name || I18n.t("resident.deleted_account")} (#${event.actor_ref}) · ${role}`
                    : event.actor_role === 'system' ? I18n.t("resident.system") : I18n.t("resident.archive_author_unknown");
                const time = document.createElement('time');
                time.dateTime = event.created_at;
                time.title = event.created_at+' (UTC)';
                time.textContent = I18n.date(event.created_at,{dateStyle:'short',timeStyle:'short'});
                item.append(heading, actor, time);
                if (event.event_type !== 'message' && event.new_status) {
                    const status = document.createElement('p');
                    status.textContent = (event.old_status ? (statusLabels[event.old_status] || event.old_status)+' → ' : '')
                        + (event.new_status === 'legacy' && event.legacy_status ? event.legacy_status : statusLabels[event.new_status] || event.new_status);
                    item.append(status);
                }
                if (event.body) {
                    const body = document.createElement('p');
                    body.className = 'report-history-body';
                    body.textContent = event.body;
                    item.append(body);
                }
                AttachmentControls.render(item,event.attachments,signal);
                list.append(item);
                receipts.add(item,event);
            }
            cursor = result.next_cursor;
            more.hidden = cursor === null;
            more.textContent = I18n.t("resident.load_more_entries");
            feedback.textContent = list.children.length ? '' : I18n.t("resident.no_report_history_yet");
            if(focusHistory){list.parentElement.scrollIntoView({block:'start'});focusHistory=false;}
        } catch (error) {
            if (!signal.aborted) {
                feedback.textContent = error instanceof TypeError ? I18n.t("resident.cannot_connect_to_the_application_try_again") : error.message;
                more.textContent = I18n.t("resident.try_again");
                more.hidden = false;
            }
        } finally {
            loading = false;
            if (!signal.aborted) more.disabled = false;
        }
    }
    more.onclick = nextPage;
    nextPage();
}
$('#modal .close').onclick=()=>$('#modal').close();
function reportModal(){ $('#modal-body').innerHTML=`<div class="modal-inner">
    <small><span data-i18n="resident.resident_report">ZGŁOSZENIE MIESZKAŃCA</span></small><h2 id="modal-title"><span data-i18n="resident.report_a_city_problem">Zgłoś problem w mieście</span></h2>
    <p><span data-i18n="resident.describe_the_problem_and_mark_its_location_we_will_handle_the_rest_together">Opisz, co wymaga uwagi, i zaznacz miejsce na mapie. Resztą zajmiemy się wspólnie.</span></p>
    <div class="report-form-grid">
      <label><span data-i18n="resident.problem_title">Tytuł problemu</span><input name="title" required placeholder="np. Uszkodzona ławka" data-i18n-placeholder="resident.e_g_damaged_bench"></label>
      <label><span data-i18n="resident.category">Kategoria</span><select name="category_id">${state.categories.map(c=>`<option value="${c.id}">${esc(categoryText(c))}</option>`).join('')}</select></label>
      <div class="form-wide"><label><span data-i18n="resident.description">Opis</span> <span class="optional"><span data-i18n="resident.optional_with_a_photo">(opcjonalny przy zdjęciu)</span></span><textarea name="description" id="description" placeholder="Co się stało? Dodaj szczegóły, które pomogą rozwiązać problem." data-i18n-placeholder="resident.what_happened_add_details_that_will_help_resolve_the_problem"></textarea></label>
      <button type="button" class="ai-fill" id="describe"><span data-i18n="resident.suggest_a_photo_description">✦ Zaproponuj opis ze zdjęcia</span></button>
      <p id="photo-ai-feedback" class="photo-ai-feedback" role="status" aria-live="polite"></p></div>
    </div>
    <div class="form-location-panel">    <fieldset class="location-picker">
      <legend><span data-i18n="resident.problem_location">Lokalizacja problemu</span></legend>
      <label for="location-address"><span data-i18n="resident.address">Adres</span></label>
      <div class="address-search">
        <input id="location-address" maxlength="250" placeholder="np. Długa 7, Kraków" enterkeyhint="search" autocomplete="off" data-i18n-placeholder="resident.e_g_d_uga_7_krak_w">
        <button type="button" class="ghost" id="location-search"><span data-i18n="resident.search">Szukaj</span></button>
      </div>
      <div id="location-results"></div>
      <button type="button" class="ghost" id="location-gps"><span data-i18n="resident.use_my_location_gps">Użyj mojej lokalizacji (GPS)</span></button>
      <p id="location-help"><span data-i18n="resident.you_can_also_select_a_point_on_the_map">Możesz też wskazać miejsce na mapie.</span></p>
      <span class="sr-only" id="map-keys"><span data-i18n="resident.move_the_map_with_arrow_keys_press_enter_to_select_its_centre">Przesuwaj mapę strzałkami. Naciśnij Enter, aby zaznaczyć jej środek.</span></span>
      <div id="location-map" role="region" aria-label="Mapa miejsca zgłoszenia" aria-describedby="location-help map-keys" data-i18n-label="resident.report_location_map"></div>
      <p id="tile-error" role="status" hidden><span data-i18n="resident.map_unavailable_search_for_an_address_or_use_gps">Nie udało się wczytać mapy. Możesz wyszukać adres lub użyć GPS.</span></p>
      <p id="location-status" role="status"></p>
    </fieldset></div>
    <label class="photo-upload-label"><span data-i18n="resident.problem_photo">Zdjęcie problemu</span> <span class="optional"><span data-i18n="resident.optional_jpeg_png_webp_or_gif_up_to_8_mb_and_25_megapixels">(opcjonalnie; JPEG, PNG, WebP lub GIF, do 8 MB i 25 megapikseli)</span></span><input type="file" accept="image/jpeg,image/png,image/webp,image/gif" id="photo"></label>
    <div id="photo-preview" class="photo-preview" hidden><img id="photo-preview-image" alt="Podgląd wybranego zdjęcia problemu" data-i18n-alt="resident.selected_photo_preview"></div>
    <input type="hidden" name="photo_data"><input type="hidden" name="photo_name">
    <div class="form-actions"><p><span data-i18n="resident.ai_suggestions_send_the_photo_to_google_gemini_a_photo_with_an_empty_description_is_a">Sugestia AI wymaga przesłania zdjęcia do Google Gemini. Zdjęcie z pustym opisem również zostanie przesłane do Gemini.</span></p><button class="primary submit"><span data-i18n="resident.submit_report">Wyślij zgłoszenie →</span></button></div>
    </div>`;
    I18n.render($('#modal-body'));
    const modal = $('#modal');
    const form = $('#modal-form');
    const photo = $('#photo');photo.classList.add('sr-only');photo.tabIndex=-1;
    const captureLife=new AbortController();
    modal.addEventListener('close',()=>captureLife.abort(),{once:true});
    const captureActions=document.createElement('div');captureActions.className='capture-actions';
    photo.parentElement.insertAdjacentElement('afterend',captureActions);
    PhotoCapture.button(captureActions,photo,captureLife.signal);
    const photoPreview = $('#photo-preview');
    const photoPreviewImage = $('#photo-preview-image');
    const description = $('#description');
    const describe = $('#describe');
    const photoFeedback = $('#photo-ai-feedback');
    const submit = form.querySelector('button.submit');
    const photoData = form.elements.photo_data;
    const photoName = form.elements.photo_name;
    let suggestion = null;
    let usingSuggestion = false;
    let reading = false;
    let generating = false;
    let saving = false;
    let resolvingAddress = false;

    function updateButtons() {
        const busy = reading || generating || saving;
        describe.disabled = busy || !photoData.value;
        submit.disabled = busy || resolvingAddress;
    }
    updateButtons();
    description.onbeforeinput = event => {
        if (description.selectionStart === 0 && description.selectionEnd === description.value.length
                && (event.inputType.startsWith('insert') || event.inputType.startsWith('delete'))) {
            usingSuggestion = false;
        }
    };
    description.oninput = () => {
        if (!description.value.trim()) usingSuggestion = false;
        if (suggestion !== null && description.value.trim() === suggestion) usingSuggestion = true;
    };
    photo.onchange = () => {
        photoFeedback.textContent = '';
        const file = photo.files[0];
        photoData.value = '';
        photoName.value = '';
        photoPreview.hidden = true;
        photoPreviewImage.removeAttribute('src');
        reading = Boolean(file);
        updateButtons();
        if (!file) return;
        if (!['image/jpeg','image/png','image/webp','image/gif'].includes(file.type) || file.size > 8 * 1024 * 1024) {
            reading = false;
            photo.value = '';
            photoFeedback.textContent = I18n.t("resident.choose_jpeg_png_webp_or_gif_up_to_8_mb");
            updateButtons();
            return;
        }
        const reader = new FileReader();
        reader.onloadend = () => {
            if (photo.files[0] !== file) return;
            reading = false;
            if (reader.result) {
                photoData.value = reader.result;
                photoName.value = file.name;
                photoPreviewImage.src = reader.result;
                photoPreview.hidden = false;
            } else toast(I18n.t("resident.could_not_load_the_photo"));
            updateButtons();
        };
        reader.readAsDataURL(file);
    };
    describe.onclick = async () => {
        const image = photoData.value;
        if (!image) { photoFeedback.textContent = I18n.t("resident.choose_a_photo_first"); return; }
        generating = true;
        updateButtons();
        describe.textContent = I18n.t("resident.ai_is_analysing_the_photo");
        photoFeedback.textContent = I18n.t("resident.analysing_the_photo_keep_this_form_open");
        const originalText = description.value;
        try {
            const response = await api('/api/ai/describe', {image_data:image});
            const result = await response.json();
            if (!modal.open || !description.isConnected || photoData.value !== image) return;
            if (!response.ok) {
                photoFeedback.textContent = result.error || I18n.t("resident.could_not_analyse_the_photo");
                return;
            }
            if (description.value !== originalText) {
                photoFeedback.textContent = I18n.t("resident.the_description_changed_during_analysis_your_text_was_kept");
                return;
            }
            description.value = result.description;
            suggestion = description.value.trim();
            usingSuggestion = true;
            photoFeedback.textContent = I18n.t("resident.description_ready_review_and_edit_it_before_submitting");
            toast(I18n.t("resident.suggestion_ready_you_can_edit_it_now"));
        } catch {
            photoFeedback.textContent = I18n.t("resident.could_not_get_an_ai_suggestion_try_again");
        } finally {
            generating = false;
            describe.textContent = I18n.t("resident.suggest_a_photo_description");
            updateButtons();
        }
    };
    form.onsubmit = async event => {
        event.preventDefault();
        if (submit.disabled) return;
        const reportLocation = picker.selectedLocation();
        if (!reportLocation) return;
        saving = true;
        updateButtons();
        try {
            const data = {...Object.fromEntries(new FormData(form)), ...reportLocation};
            data.description_source = usingSuggestion
                ? (data.description.trim() === suggestion ? 'ai' : 'ai_edited') : 'manual';
            const response = await api('/api/reports', data);
            const result = await response.json();
            if (!response.ok) return toast(result.error);
            if (description.isConnected && modal.open) modal.close();
            toast(I18n.t("resident.report_saved"));
            await load();
            location.hash = '/reports/' + result.id;
        } catch {
            toast(I18n.t("resident.could_not_save_the_report"));
        } finally {
            saving = false;
            updateButtons();
        }
    };
    modal.showModal();
    const picker = createLocationPicker(modal, busy => {
        resolvingAddress = busy;
        updateButtons();
    });
}
$('#hero-report').onclick=reportModal;$('#my-report-button').onclick=reportModal;
let chatHistory=[];
let chatBusy=false;
let chatRetry=null;
const chatSurfaceDisposers=[];
const chatWelcome='Cześć! Widzę wszystkie zgłoszenia i ich opisy, adresy, kategorie oraz statusy. Mogę wyjaśnić, czego dotyczą, podsumować problemy, otworzyć mapę lub zaproponować priorytety. Zapytaj też o konkretne zgłoszenie, np. #1.';
function addChatMessage(role,text,label,formatted=false){
    const element=document.createElement('div');
    element.className=`message ${role}`;
    if(label){const heading=document.createElement('b');heading.textContent=label;element.append(heading)}
    if(text instanceof Node)element.append(text);
    else if(formatted){element.classList.add('formatted-message');element.append(renderChatText(text))}
    else{const paragraph=document.createElement('p');paragraph.textContent=text;element.append(paragraph)}
    $('#chat-messages').append(element);
    element.scrollIntoView({block:'nearest'});
    return element;
}
const chatPriorities={critical:{label:'Krytyczny',rank:0},high:{label:'Wysoki',rank:1},medium:{label:'Średni',rank:2},low:{label:'Niski',rank:3}};
function chatNode(tag,className,text){
    const element=document.createElement(tag);
    if(className)element.className=className;
    if(text!==undefined)element.textContent=text;
    return element;
}
function renderChatAnalysis(result){
    if(typeof result.summary!=='string'||!result.summary.trim()||!Array.isArray(result.reports)
        ||result.reports.some(report=>!report||!Number.isInteger(report.id)||!Object.hasOwn(chatPriorities,report.priority)||typeof report.reason!=='string'||!report.reason.trim())){
        throw new Error('Nie udało się odczytać analizy zgłoszeń. Spróbuj ponownie.');
    }
    const element=document.createElement('div');
    element.append(chatNode('p','analysis-summary',result.summary));
    const cards=chatNode('div','analysis-reports');
    const reports=[...result.reports].sort((a,b)=>chatPriorities[a.priority].rank-chatPriorities[b.priority].rank);
    const canApprove = reports.length && typeof result.proposal_token === 'string';
    const choices = new Map();
    for(const report of reports){
        const card=chatNode('article',`analysis-report priority-${report.priority}`);
        const heading=chatNode('div','analysis-report-heading');
        const link=chatNode('a','analysis-id report-link',`#${report.id}`);
        link.href='#/reports/'+report.id;
        heading.append(link,chatNode('span',`priority-badge priority-${report.priority}`,chatPriorities[report.priority].label));
        card.append(heading,chatNode('h4','',report.title||`Zgłoszenie #${report.id}`));
        if (canApprove) {
            const choice = chatNode('label', 'priority-choice-label');
            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.className = 'priority-choice';
            checkbox.checked = true;
            checkbox.dataset.reportId = String(report.id);
            checkbox.setAttribute('aria-label', 'Zatwierdź priorytet zgłoszenia #' + report.id);
            const text = chatNode('span', '', 'Zatwierdź tę propozycję');
            choice.append(checkbox, text);
            card.append(choice);
            choices.set(report.id, {checkbox, text, card});
        }
        const details=chatNode('dl','analysis-details');
        for(const [name,value] of [['Kategoria',report.category],['Adres',report.address],['Status',report.status],['Zapisany priorytet',reportPriorityLabel(report.current_priority)]]){
            const row=chatNode('div','');
            row.append(chatNode('dt','',name),chatNode('dd','',value||'Brak danych'));
            details.append(row);
        }
        card.append(details,chatNode('p','analysis-reason',report.reason));
        if(Array.isArray(report.similar_to)&&report.similar_to.length){
            const related=chatNode('p','analysis-related','Podobne zgłoszenia: ');
            report.similar_to.forEach((id,index)=>{
                if(index)related.append(', ');
                const peer=chatNode('a','report-link','#'+id);
                peer.href='#/reports/'+id;
                related.append(peer);
            });
            card.append(related);
            if(typeof report.evidence==='string')card.append(chatNode('blockquote','analysis-evidence',report.evidence));
        }
        cards.append(card);
    }
    if (canApprove) {
        element.append(chatNode('p','analysis-note','Zaznacz propozycje, które zatwierdzasz. Niezatwierdzone priorytety pozostaną bez zmian.'));
    }
    element.append(cards);
    if (canApprove) {
        const approved = new Set();
        let busy = false;
        const selectionBar = chatNode('div', 'priority-selection-toolbar');
        const summary = chatNode('p', 'priority-selection-summary');
        summary.setAttribute('role', 'status');
        const toggles = chatNode('div', 'priority-selection-toggles');
        const selectAll = chatNode('button', 'link priority-select-all', 'Zaznacz wszystkie');
        const clearAll = chatNode('button', 'link priority-clear-all', 'Odznacz wszystkie');
        selectAll.type = clearAll.type = 'button';
        toggles.append(selectAll, clearAll);
        selectionBar.append(summary, toggles);
        cards.before(selectionBar);
        const actions = chatNode('div', 'priority-apply-actions');
        const saveButtons = chatNode('div', 'priority-save-buttons');
        const selectedButton = chatNode('button', 'primary priority-apply');
        const allButton = chatNode('button', 'ghost priority-apply-all');
        selectedButton.type = allButton.type = 'button';
        const feedback = chatNode('p', 'priority-apply-feedback', 'Propozycja jest ważna przez 30 minut.');
        feedback.setAttribute('role', 'status');

        function remainingIds() { return reports.filter(report => !approved.has(report.id)).map(report => report.id); }
        function selectedIds() { return remainingIds().filter(id => choices.get(id).checkbox.checked); }
        function updateControls() {
            actions.setAttribute('aria-busy', String(busy));
            selectionBar.setAttribute('aria-busy', String(busy));
            const remaining = remainingIds().length;
            const selected = selectedIds().length;
            for (const [id, choice] of choices) {
                const saved = approved.has(id);
                choice.checkbox.disabled = busy || saved;
                if (saved) choice.checkbox.checked = true;
                choice.text.textContent = saved ? 'Priorytet zapisany' : 'Zatwierdź tę propozycję';
                choice.card.classList.toggle('priority-approved', saved);
            }
            summary.textContent = 'Zapisane: ' + approved.size + ' / ' + reports.length + '. Wybrane: ' + selected + '.';
            selectedButton.disabled = busy || !selected;
            allButton.disabled = busy || !remaining;
            selectAll.disabled = clearAll.disabled = busy || !remaining;
            selectedButton.textContent = remaining ? 'Zapisz wybrane (' + selected + ')' : 'Priorytety zapisane';
            allButton.textContent = remaining ? 'Zapisz wszystkie (' + remaining + ')' : 'Wszystkie zapisane';
        }
        async function approve(reportIds) {
            if (busy || !reportIds.length) return;
            busy = true;
            updateControls();
            feedback.textContent = 'Zapisywanie priorytetów…';
            feedback.classList.remove('priority-apply-error');
            try {
                // A separate endpoint makes an older backend fail safely instead
                // of ignoring this selection and applying the entire proposal.
                const response = await api('/api/ai/priorities/apply-selected', {
                    proposal_token: result.proposal_token, report_ids: reportIds,
                });
                const saved = await response.json();
                if (!response.ok) throw new Error(saved.error || 'Nie udało się zapisać priorytetów.');
                if (!Array.isArray(saved.approved_ids)) throw new Error('Nie udało się odczytać potwierdzenia zapisu.');
                for (const id of saved.approved_ids) if (choices.has(id)) approved.add(id);
                feedback.textContent = saved.already_applied ? 'Te propozycje zostały już zapisane. Nie nadpisano późniejszych zmian.'
                    : 'Zapisano priorytety zgłoszeń: ' + saved.newly_applied_count + '. Inne zgłoszenia nie zostały zmienione.';
                await load();
            } catch (error) {
                feedback.textContent = error instanceof TypeError ? 'Nie można połączyć się z aplikacją. Spróbuj ponownie.' : error.message;
                feedback.classList.add('priority-apply-error');
            } finally {
                busy = false;
                updateControls();
            }
        }
        selectAll.onclick = () => { for (const id of remainingIds()) choices.get(id).checkbox.checked = true; updateControls(); };
        clearAll.onclick = () => { for (const id of remainingIds()) choices.get(id).checkbox.checked = false; updateControls(); };
        for (const choice of choices.values()) choice.checkbox.addEventListener('change', updateControls);
        selectedButton.onclick = () => approve(selectedIds());
        allButton.onclick = () => approve(remainingIds());
        updateControls();
        saveButtons.append(selectedButton, allButton);
        actions.append(saveButtons, feedback);
        element.append(actions);
    }
    const transcript = result.summary+'\n'+reports.map(report=>`#${report.id} — ${chatPriorities[report.priority].label}: ${report.reason}${Array.isArray(report.similar_to)?' Podobne: '+report.similar_to.map(id=>`#${id}`).join(', '):''}`).join('\n');
    return {node: element, transcript};
}
function resetChat(){
    if(chatBusy)return;
    chatHistory=[];
    chatRetry=null;
    chatSurfaceDisposers.splice(0).forEach(dispose=>dispose());
    $('#chat-messages').replaceChildren();
    addChatMessage('bot',chatWelcome,'Asystent CityReport');
    $('#chat-status').textContent='Przy każdym pytaniu pobieram aktualne dane wszystkich zgłoszeń.';
    $('#chat-input').focus();
}
async function sendChat(message,mode='chat',reportIds){
    if(chatBusy||state.user?.role!=='Administrator')return;
    const input=$('#chat-input');
    const question=message.trim();
    if(!question)return;
    if(question.length>2000){toast('Pytanie może mieć maksymalnie 2000 znaków.');return}
    chatBusy=true;
    $$('#chat-form button,[data-chat-prompt],#chat-reset').forEach(button=>button.disabled=true);
    input.disabled=true;
    addChatMessage('user',question);
    input.value='';
    const pending=addChatMessage('bot',mode==='prioritize'?'Ustalam sugerowane priorytety nierozwiązanych zgłoszeń…':'Analizuję aktualne zgłoszenia…','Asystent CityReport');
    $('#chat-messages').setAttribute('aria-busy','true');
    try{
        const response=await api('/api/ai/chat',{message:question,history:chatHistory.slice(-12),mode,ui:'a2ui',...(reportIds?{report_ids:reportIds}:{})});
        if(response.status===401)throw new Error('Sesja wygasła. Zaloguj się ponownie.');
        let result;
        try{result=await response.json()}catch{throw new Error('Serwer zwrócił nieprawidłową odpowiedź. Spróbuj ponownie.')}
        if(!result||typeof result!=='object')throw new Error('Serwer zwrócił nieprawidłową odpowiedź. Spróbuj ponownie.');
        if(!response.ok)throw new Error(result.error||'Nie udało się uzyskać odpowiedzi.');
        pending.remove();
        let answer;
        const analysis=['prioritize','similar'].includes(result.mode||mode);
        if(result.a2ui || analysis){
            const reply=result.a2ui ? renderChatSurface(result.a2ui) : renderChatAnalysis(result);
            answer=reply.transcript;
            const element=addChatMessage('bot',reply.node,result.mode==='map'?'Asystent CityReport':`Asystent • ${result.model}`);
            if(reply.dispose)chatSurfaceDisposers.push(reply.dispose);
            element.classList.add(analysis ? 'analysis-message' : 'formatted-message');
            reply.mount?.();
            if(analysis)element.scrollIntoView({block:'start'});
        }
        else{
            if(typeof result.answer!=='string'||!result.answer.trim())throw new Error('Model nie zwrócił odpowiedzi. Spróbuj ponownie.');
            answer=result.answer;
            addChatMessage('bot',answer,`Asystent • ${result.model}`,true);
        }
        chatHistory.push({role:'user',content:question},{role:'assistant',content:answer.slice(0,6000)});
        chatHistory=chatHistory.slice(-12);
        chatRetry=null;
        $('#chat-status').textContent=`Analizowane zgłoszenia: ${result.report_count}. Dane z ${I18n.date(result.context_updated_at,{dateStyle:'short',timeStyle:'short'})}.`;
    }catch(error){
        pending.remove();
        const message=error instanceof TypeError?'Nie można połączyć się z aplikacją. Sprawdź połączenie i spróbuj ponownie.':error.message;
        addChatMessage('bot',`${message} Możesz ponowić pytanie.`, 'Nie udało się odpowiedzieć');
        input.value=question;
        chatRetry={question,mode,reportIds};
    }finally{
        chatBusy=false;
        $('#chat-messages').setAttribute('aria-busy','false');
        $$('#chat-form button,[data-chat-prompt],#chat-reset').forEach(button=>button.disabled=false);
        input.disabled=false;
        input.focus();
    }
}
$('#chat-form').onsubmit=event=>{event.preventDefault();const question=$('#chat-input').value;const retry=chatRetry?.question===question.trim()?chatRetry:null;sendChat(question,retry?.mode||'chat',retry?.reportIds)};
$$('[data-chat-prompt]').forEach(button=>button.onclick=()=>sendChat(button.dataset.chatPrompt,button.dataset.chatMode||'chat'));
$('#chat-reset').onclick=resetChat;
document.addEventListener('cityreport:languagechange',()=>{adminReportCollator=new Intl.Collator(I18n.locale(),{numeric:true,sensitivity:'base'});load();});
load();



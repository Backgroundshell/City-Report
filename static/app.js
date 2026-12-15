const I18n=window.CityReportI18n;
let state={};let filter='all';const $=s=>document.querySelector(s);const $$=s=>document.querySelectorAll(s);const esc=v=>String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const safeColor = value => /^#[0-9a-f]{6}$/i.test(value) ? value : '#2f80ed';
async function api(url,data,signal){const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json',...I18n.headers()},body:JSON.stringify(data),signal});if(response.status===401)window.location.replace('/login');return response}
let overviewPage=1,overviewUntil,overviewRevision,overviewRequest;
function overviewParameters(){
    const query=new URLSearchParams(),q=$('#report-query')?.value.trim(),status=$('#report-status-filter')?.value||'all',sort=$('#admin-sort')?.value||'date-desc';
    if(q)query.set('q',q);if(status!=='all')query.set('status',status);if(sort!=='date-desc')query.set('sort',sort);
    if(overviewPage>1){query.set('page',String(overviewPage));if(overviewUntil!==undefined)query.set('until',String(overviewUntil));if(overviewRevision)query.set('revision',overviewRevision);}
    return query.size?'?'+query:'';
}
function renderOverviewPagination(){
    const parent=$('#overview-pagination');parent.replaceChildren();const data=state.pagination;if(!data)return;
    parent.hidden=state.user?.role!=='Administrator'||data.total<=data.page_size||!['admin','admin-reports','admin-map','ai'].includes(document.body.dataset.view);
    const label=document.createElement('span');label.textContent=I18n.t('performance.page',{page:I18n.number(data.page),total:I18n.number(data.total)});parent.append(label);
    for(const [key,next,disabled] of [['resident.previous',data.page-1,data.page===1],['resident.next',data.page+1,!data.has_more]]){
        const button=document.createElement('button');button.type='button';button.className='ghost';button.textContent=I18n.t(key);button.disabled=disabled;button.onclick=()=>{overviewPage=next;load();};parent.append(button);
    }
}
function refreshOverview(){overviewPage=1;overviewUntil=undefined;overviewRevision=undefined;load();}
async function load(){overviewRequest?.abort();overviewRequest=new AbortController();const signal=overviewRequest.signal;try{
    await I18n.ready;
    let response=await fetch('/api/overview'+overviewParameters(),{signal,headers:I18n.headers()});
    if(response.status===401){window.location.replace('/login'+location.hash);return}
    if(response.status===409){overviewPage=1;overviewUntil=undefined;overviewRevision=undefined;toast(I18n.t('performance.changed'));return load();}if(!response.ok)throw new Error(I18n.t("resident.could_not_load_reports"));
    state=await response.json();if(signal.aborted)return;overviewUntil=state.pagination?.until;overviewRevision=state.pagination?.revision;await I18n.syncUser(state.user);if(signal.aborted)return;
    if(state.locale!==I18n.locale()){
        response=await fetch('/api/overview'+overviewParameters(),{signal,headers:I18n.headers()});
        if(response.status===409){overviewPage=1;overviewUntil=undefined;overviewRevision=undefined;toast(I18n.t('performance.changed'));return load();}if(!response.ok)throw new Error(I18n.t("resident.could_not_load_reports"));
        state=await response.json();
    }
    const categorySelect=$('#modal [name=category_id]');
    if(categorySelect)for(const option of categorySelect.options){const category=state.categories.find(item=>String(item.id)===option.value);if(category)option.textContent=categoryText(category);}
    render();renderAccount();renderRoute();document.body.dataset.locale=I18n.locale();document.body.classList.remove('auth-pending');
}catch(error){if(error.name!=='AbortError')toast(error.message)}}
const localizedStatus = status => {const code={'Nowe':'new','W toku':'in_progress','Rozwiązane':'resolved','Odrzucone':'rejected'}[status];return code?I18n.t('status.'+code):status || '';};
const statusText = report => report.status_code ? I18n.t('status.'+report.status_code) : localizedStatus(report.status);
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
        [I18n.t("dashboard.total"), state.metrics.reports, I18n.t("admin.all_city_reports_at_a_glance"), 'M4 4h16v16H4z M8 8h8 M8 12h8 M8 16h4'],
        [I18n.t('status.new'), state.metrics.new, I18n.t("admin.awaiting_review"), 'M12 5v14 M5 12h14'],
        [I18n.t('status.in_progress'), state.metrics.progress, I18n.t("admin.work_in_your_city"), 'M12 8v4l3 2 M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0'],
        [I18n.t('status.resolved'), state.metrics.resolved, I18n.t("admin.completed_cases"), 'm6 12 4 4 8-8'],
        [I18n.t('status.rejected'),state.metrics.rejected,I18n.t("admin.with_an_explanation_for_the_resident"),'m6 6 12 12 M18 6 6 18'],
    ];
    panel.innerHTML = items.map(([label, count, description, path]) =>
        `<article class="overview-stat"><div><small>${esc(label)}</small><span class="stat-symbol" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${path}"/></svg></span></div><strong>${I18n.number(Number(count)||0)}</strong><p>${esc(description)}</p></article>`
    ).join('');
}
$('#logout').onclick=async()=>{const button=$('#logout');button.disabled=true;try{const response=await api('/api/logout',{});if(!response.ok&&response.status!==401)throw new Error(I18n.t("resident.could_not_sign_out_try_again"));window.location.replace('/login')}catch(error){toast(error.message);button.disabled=false}};
function render(){$('#recent').innerHTML=state.reports.filter(report=>report.user_id===state.user.id).map(card).join('')||'<p class="empty">'+esc(I18n.t('resident.you_have_no_reports_yet'))+'</p>';if($('#report-grid'))$('#report-grid').innerHTML=state.reports.filter(r=>(filter==='all'||r.status===filter)&&([r.title,r.address,r.category_name].join(' ').toLowerCase().includes(($('#search')?.value||'').toLowerCase()))).map(card).join('');renderAdminTable();$('#category-list').innerHTML=state.categories.map(c=>`<div class="category"><i style="background:${safeColor(c.color)}"></i>${esc(categoryText(c))}<small>${esc(I18n.t('reports.count',{},(state.admin_summary?.categories[String(c.id)]??state.reports.filter(r=>r.category_id===c.id).length)))}</small></div>`).join('');renderAudit();I18n.render()}
const auditLabels = {
    'system.initialized':'admin.demo_data_created', 'system.fixtures_created':'admin.ai_test_reports_added',
    'system.reports_deleted':'admin.reports_deleted', 'account.registered':'admin.resident_account_created',
    'report.created':'resident.report_created', 'report.status_changed':'admin.report_status_changed',
    'report.priority_changed':'admin.report_priority_changed', 'category.created':'admin.category_added',
    'city.case_created':'admin.city_case_created_demo', 'city.message_created':'admin.city_case_message_saved_demo',
    'city.case_updated':'admin.city_case_updated_demo', 'ai.chat_completed':'admin.assistant_request_completed',
    'account.google_linked':'google.linked','account.google_unlinked':'google.unlinked','account.password_changed':'password.audit', 'account.language_changed':'admin.account_language_changed', 'report.message_created':'admin.audit_message_created',
    'ai.photo_described':'admin.photo_description_suggested',
};
function renderAudit() {
    const list = $('#audit-list');
    list.replaceChildren();
    for (const event of state.events || []) {
        const row = document.createElement('div');
        row.className = 'audit-row';
        row.dataset.eventCode = event.event_code || 'legacy';
        const kind = document.createElement('b');
        kind.textContent = !auditLabels[event.event_code] ? event.event_type : ({CREATE:I18n.t('admin.audit_create'),UPDATE:I18n.t('admin.audit_update'),DELETE:I18n.t('admin.audit_delete'),SYSTEM:I18n.t('admin.audit_system'),ADMIN:I18n.t('admin.audit_admin'),MIESZKANIEC:I18n.t('admin.audit_resident'),AI:I18n.t('admin.audit_ai')})[event.event_type] || event.event_type;
        const content = document.createElement('div');
        content.className = 'audit-content';
        const label = document.createElement('span');
        label.textContent = `#${event.id} ${(auditLabels[event.event_code]?I18n.t(auditLabels[event.event_code]):event.details)}`;
        const actor = document.createElement('span');
        actor.className = 'audit-actor';
        actor.textContent = event.actor_kind === 'system' ? I18n.t("resident.system") : event.actor_kind === 'user'
            ? `${event.actor_name || I18n.t("resident.deleted_account")} (#${event.actor_ref})` : I18n.t("resident.archive_author_unknown");
        const context = document.createElement('span');
        context.className = 'audit-context';
        const data = event.context || {};
        if (Number.isSafeInteger(data.report_id) && data.report_id > 0) {
            const link = document.createElement('a');
            link.href = '#/reports/' + data.report_id;
            link.textContent = I18n.t('resident.report_number',{id:data.report_id});
            context.append(link);
        }
        const status = {new:I18n.t('status.new'),open:I18n.t("admin.open_2abc8f"),in_progress:I18n.t('status.in_progress'),resolved:I18n.t('status.resolved'),rejected:I18n.t('status.rejected')};
        const values = [];
        if (data.case_id) values.push(I18n.t("admin.case") + data.case_id);
        if (data.report_status) values.push(I18n.t("admin.status") + (status[data.report_status] || data.report_status));
        if (data.case_status) values.push(I18n.t("admin.case_stage") + (status[data.case_status] || data.case_status));
        if (data.department) values.push(I18n.t("admin.service") + ({roads:I18n.t("admin.roads_and_pavements"),lighting:I18n.t("category.lighting"),cleaning:I18n.t("admin.cleaning"),greenery:I18n.t("category.greenery")}[data.department] || data.department));
        if (data.priority) values.push(I18n.t("admin.priority_7eb29b") + reportPriorityLabel(data.priority));
        if (data.source) values.push(data.source === 'ai' ? I18n.t("admin.approved_from_ai") : I18n.t("admin.manual_change"));
        if (data.direction) values.push(data.direction === 'incoming' ? I18n.t("admin.service_reply_demo") : I18n.t('admin.message_to_city_services'));
        if (data.category_id) values.push(I18n.t("admin.category") + data.category_id);
        if (data.account_id) values.push(I18n.t("admin.account") + data.account_id);
        if (data.mode) values.push(I18n.t("admin.mode") + ({chat:I18n.t("admin.chat"),map:I18n.t("admin.map"),prioritize:I18n.t("admin.priorities"),similar:I18n.t("admin.similar_reports")}[data.mode] || data.mode));
        if (Number.isSafeInteger(data.report_count)) values.push(I18n.t("admin.report_count") + data.report_count);
        if (data.attachment) values.push(I18n.t("admin.with_photo"));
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
                comparison = adminReportCollator.compare(field==='category_name'?categoryText(a):a[field] || '', field==='category_name'?categoryText(b):b[field] || '');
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
        (statusFilter === 'all' || report.status_code === statusFilter)
        && [report.id, report.title, report.address, report.category_name,categoryText(report)].join(' ').toLocaleLowerCase(I18n.locale()).includes(query)
    );
    const reports = sortedAdminReports(matching, $('#admin-sort').value);
    if ($('#report-result-count')) $('#report-result-count').textContent = I18n.t('admin.result_count',{count:I18n.number(matching.length),total:I18n.number(state.pagination?.total??state.reports.length)});
    panel.innerHTML = '<table><thead><tr><th><span data-i18n="admin.id_problem">ID / Problem</span></th><th><span data-i18n="resident.category">Kategoria</span></th><th><span data-i18n="resident.status">Status</span></th><th><span data-i18n="admin.priority">Priorytet</span></th></tr></thead><tbody>'
        + reports.map(r => `<tr><td><b><a class="report-link" href="#/reports/${r.id}">#${r.id} ${esc(r.title)}</a></b><small>${esc(r.address)}</small></td><td>${esc(categoryText(r))}</td><td></td><td></td></tr>`).join('')
        + '</tbody></table>';
    if (!reports.length) panel.innerHTML = '<p class="empty"><span data-i18n="resident.no_reports_match_your_filters">Brak zgłoszeń spełniających wybrane kryteria.</span></p>';
    panel.querySelectorAll('tbody tr').forEach((row, index) => {
        [I18n.t("resident.report"), I18n.t("resident.category"), I18n.t("resident.status"), I18n.t("admin.priority")].forEach((label, column) => {
            row.children[column].dataset.label = label;
        });
        row.children[2].append(createStatusEditor(reports[index]));
        row.children[3].append(createPriorityEditor(reports[index]));
    });
    I18n.render(panel);
}
$('#admin-sort').addEventListener('change', refreshOverview);
function createStatusEditor(report) {
    const select = document.createElement('select');
    select.className = 'status';
    select.dataset.id = report.id;
    select.setAttribute('aria-label', I18n.t('admin.status_number',{id:report.id}));
    const statuses = ['Nowe', 'W toku', 'Rozwiązane', 'Odrzucone'];
    let saved = report.status;
    if (!statuses.includes(saved)) {
        const previous = new Option(saved || I18n.t("resident.no_data"), saved || '');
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
            toast(I18n.t("admin.status_saved"));
            await load();
        } catch (error) {
            select.value = saved || '';
            toast(error.message || I18n.t("admin.could_not_save_the_status_try_again"));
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
    select.setAttribute('aria-label', I18n.t('admin.priority_number',{id:report.id}));
    for (const [value, info] of Object.entries(chatPriorities)) select.add(new Option(info.label, value));
    select.value = saved;
    select.onchange = async () => {
        if (select.disabled || select.value === saved) return;
        const next = select.value;
        select.disabled = true;
        try {
            const response = await api('/api/reports/' + report.id + '/priority', {priority: next});
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || I18n.t("admin.could_not_save_the_priority"));
            saved = next;
            toast(I18n.t("admin.priority_saved"));
            await load();
        } catch (error) {
            select.value = saved;
            toast(error instanceof TypeError ? I18n.t("resident.cannot_connect_to_the_application") : error.message);
        } finally { select.disabled = false; }
    };
    return select;
}
function card(r){const priority=reportPriority(r.priority);return `<article class="report-card"><div class="card-top"><span class="category-dot" style="background:${safeColor(r.category_color)}"></span><small>${esc(categoryText(r))}</small><span class="${statusBadgeClass(r.status)}">${esc(statusText(r))}</span></div><h3><a class="report-link report-card-link" href="#/reports/${r.id}">${esc(r.title||I18n.t('resident.report_number',{id:r.id}))}</a></h3><p>${esc(r.description)}</p><footer><span>⌖ ${esc(r.address)}</span>${state.user.role==='Administrator'?`<span class="priority-badge priority-${priority}">${esc(reportPriorityLabel(priority))}</span>`:''}<span>#${r.id}</span></footer></article>`}
const viewRoutes = {
    settings:'/settings',
    home:'/home', 'resident-reports':'/my-reports', admin:'/admin', 'admin-reports':'/admin/reports',
    'admin-map':'/admin/map', 'admin-audit':'/admin/audit', city:'/city', ai:'/ai',
};
const viewNames = new Proxy({}, {get:(_,name)=>({
    settings:I18n.t('settings.title'),
    home:I18n.t('resident.dashboard'), 'resident-reports':I18n.t('resident.my_reports'), admin:I18n.t('resident.dashboard'), 'admin-reports':I18n.t("admin.reports"),
    'admin-map':I18n.t("admin.city_map"), 'admin-audit':I18n.t("admin.activity_log"),
    ai:I18n.t("admin.ai_assistant"), city:I18n.t("admin.contact_city_services"), detail:I18n.t("resident.report"),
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
    document.dispatchEvent(new CustomEvent('cityreport:viewchange', {detail:name}));renderOverviewPagination();
    if (['admin','ai'].includes(name)) refreshGeminiStatus();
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
        ? I18n.t("admin.a_gemini_key_is_configured_on_the_server_configuration_alone_does_not_confi")
        : I18n.t("admin.no_gemini_key_on_the_server_photo_analysis_and_the_assistant_require_config");
    config.dataset.state = result.configured ? 'configured' : 'missing';
    const availability = result.availability || (result.configured ? 'unchecked' : 'unconfigured');
    const status = $('#gemini-availability-status');
    status.dataset.state = availability;
    const messages = {
        unconfigured:I18n.t("admin.availability_not_configured_no_request_was_sent_to_gemini"),
        unchecked:I18n.t("admin.availability_not_checked_use_the_button_to_send_a_short_test_request"),
        available:I18n.t("admin.last_check_gemini_responded_successfully"),
        unavailable:I18n.t("admin.last_check_gemini_availability_could_not_be_confirmed"),
    };
    status.textContent = (messages[availability] || messages.unchecked)
        + (availability === 'unavailable' && result.message ? ' ' + result.message : '');
    const checked = $('#gemini-last-check');
    checked.hidden = !result.checked_at;
    checked.dateTime = result.checked_at || '';
    checked.textContent = result.checked_at ? I18n.t("admin.checked") + I18n.date(result.checked_at,{dateStyle:'short',timeStyle:'short'}) : '';
    checked.title = result.checked_at ? result.checked_at + ' (UTC)' : '';
    $('#gemini-check').disabled = geminiChecking || !result.configured;
}
async function refreshGeminiStatus() {
    if (state.user?.role !== 'Administrator') return;
    geminiStatusRequest?.abort();
    const request = new AbortController();
    geminiStatusRequest = request;
    try {
        const response = await fetch('/api/ai/status', {signal:request.signal,headers:I18n.headers()});
        if (!response.ok) throw new Error();
        const result = await response.json();
        if (request.signal.aborted) return;
        if (!geminiChecking) displayGeminiStatus(result);
    } catch (error) {
        if (!request.signal.aborted && !geminiChecking) $('#gemini-availability-status').textContent = I18n.t("admin.could_not_load_gemini_status_refresh_the_page_to_retry");
    }
}
$('#gemini-check').addEventListener('click', async () => {
    if (geminiChecking || state.user?.role !== 'Administrator') return;
    geminiChecking = true;
    geminiStatusRequest?.abort();
    const button = $('#gemini-check');
    button.disabled = true;
    button.textContent = I18n.t("admin.checking");
    button.setAttribute('aria-busy', 'true');
    const request = new AbortController();
    const timer = setTimeout(() => request.abort(), 20000);
    try {
        const response = await api('/api/ai/check', {}, request.signal);
        const result = await response.json();
        if (!response.ok) throw new Error(response.status === 429
            ? I18n.t("admin.a_check_is_already_running_or_the_limit_was_reached_try_again_shortly")
            : I18n.t("admin.could_not_check_gemini_try_again"));
        geminiChecking = false;
        displayGeminiStatus(result);
    } catch (error) {
        $('#gemini-availability-status').textContent = error.name === 'AbortError'
            ? I18n.t("admin.the_check_timed_out_refresh_the_page_for_the_latest_result") : error.message;
    } finally {
        clearTimeout(timer);
        geminiChecking = false;
        button.disabled = $('#gemini-config-status').dataset.state === 'missing';
        button.textContent = I18n.t("admin.check_availability");
        button.removeAttribute('aria-busy');
    }
});
function toast(t){let e=$('#toast');e.textContent=t;e.classList.add('show');setTimeout(()=>e.classList.remove('show'),2500)}
let detailRequest;
let previousSection;
let previousResidentRoute;
let lastRenderedRoute;
function renderRoute() {
    if (!state.user) return;
    detailRequest?.abort();
    const route = location.hash.slice(1);
    const routeChanged=lastRenderedRoute!==route;lastRenderedRoute=route;
    const residentRoute = /^\/my-reports(?:\?[^#]*)?$/.test(route) && state.user.role==='Mieszkaniec';
    if (!residentRoute) window.ResidentReports?.cancel();
    const cityRoute = /^\/city(?:\/([1-9]\d{0,18}))?$/.exec(route);
    if (!cityRoute) cancelCityView(routeChanged);
    const match = /^\/reports\/([1-9]\d{0,18})(?:\/(history))?$/.exec(route);
    if (match) {
        detailRequest = new AbortController();
        showReport(match[1], detailRequest.signal,!!match[2]);
        return;
    }
    const admin = state.user.role === 'Administrator';
    previousSection = admin
        ? cityRoute ? 'city' : Object.keys(viewRoutes).find(name => name !== 'home' && viewRoutes[name] === route) || 'admin'
        : route==='/settings' ? 'settings' : residentRoute ? 'resident-reports' : 'home';
    if ((!cityRoute || !admin) && !residentRoute) {
        const canonical = viewRoutes[previousSection];
        if (route !== canonical) history.replaceState(null, '', '#' + canonical);
    }
    view(previousSection);
    if(previousSection==='settings')window.CityReportSettings?.render(state.user);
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
        priorityInfo.textContent = admin ? (report.priority_source === 'ai' ? I18n.t("admin.saved_from_ai") + (report.priority_reason || '')
            : report.priority_source === 'manual' ? I18n.t("admin.priority_set_manually") : I18n.t("admin.default_priority_for_a_new_report")) : '';
        const priorityAI = $('#detail-ai-priority');
        priorityAI.hidden = !admin;
        priorityAI.onclick = admin ? () => {
            location.hash = '/ai';
            sendChat(I18n.t('admin.suggest_number',{id:report.id}), 'prioritize', [report.id]);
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
            source.textContent = {ai:I18n.t("admin.ai_generated_description"), ai_edited:I18n.t("admin.ai_description_edited_by_the_reporter"),
                manual:I18n.t("admin.reporter_s_description")}[report.description_source] || I18n.t("admin.description_source_unknown");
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
    function photoError(message) {
        photoFeedback.textContent = message;
        photoFeedback.classList.add('form-error');
        photoFeedback.setAttribute('role', 'alert');
        photoFeedback.scrollIntoView({block:'nearest'});
    }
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
        photoFeedback.classList.remove('form-error');
        photoFeedback.setAttribute('role', 'status');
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
            photoError(I18n.t("resident.choose_jpeg_png_webp_or_gif_up_to_8_mb"));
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
            } else photoError(I18n.t("resident.could_not_load_the_photo"));
            updateButtons();
        };
        reader.readAsDataURL(file);
    };
    describe.onclick = async () => {
        const image = photoData.value;
        if (!image) { photoFeedback.textContent = I18n.t("resident.choose_a_photo_first"); return; }
        generating = true;
        photoFeedback.classList.remove('form-error');
        photoFeedback.setAttribute('role', 'status');
        updateButtons();
        describe.textContent = I18n.t("resident.ai_is_analysing_the_photo");
        photoFeedback.textContent = I18n.t("resident.analysing_the_photo_keep_this_form_open");
        const originalText = description.value;
        try {
            const response = await api('/api/ai/describe', {image_data:image});
            const result = await response.json();
            if (!modal.open || !description.isConnected || photoData.value !== image) return;
            if (!response.ok) {
                photoError(result.error || I18n.t("resident.could_not_analyse_the_photo"));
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
            photoError(I18n.t("resident.could_not_get_an_ai_suggestion_try_again"));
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
            if (!response.ok) return photoError(result.error || I18n.t('resident.could_not_submit_the_report_try_again'));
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
const chatWelcome=()=>I18n.t("admin.hello_i_can_see_all_reports_with_their_descriptions_addresses_categories_an");
function addChatMessage(role,text,label,formatted=false){
    const element=document.createElement('div');
    element.className=`message ${role}`;
    if(label){const heading=document.createElement('b');if(typeof label==='object')I18n.text(heading,label.key,label.params);else heading.textContent=label;element.append(heading)}
    if(text instanceof Node)element.append(text);
    else if(formatted){element.classList.add('formatted-message');element.append(renderChatText(text))}
    else{const paragraph=document.createElement('p');paragraph.textContent=text;element.append(paragraph)}
    $('#chat-messages').append(element);
    element.scrollIntoView({block:'nearest'});
    return element;
}
const chatPriorities={critical:{get label(){return I18n.t('admin.critical')},rank:0},high:{get label(){return I18n.t('admin.high')},rank:1},medium:{get label(){return I18n.t('admin.medium')},rank:2},low:{get label(){return I18n.t('admin.low')},rank:3}};
function chatNode(tag,className,text){
    const element=document.createElement(tag);
    if(className)element.className=className;
    if(text!==undefined)element.textContent=text;
    return element;
}
function chatLabel(tag,className,key,params={}){const node=chatNode(tag,className);I18n.text(node,key,params);return node;}
function renderChatAnalysis(result){
    if(typeof result.summary!=='string'||!result.summary.trim()||!Array.isArray(result.reports)
        ||result.reports.some(report=>!report||!Number.isInteger(report.id)||!Object.hasOwn(chatPriorities,report.priority)||typeof report.reason!=='string'||!report.reason.trim())){
        throw new Error(I18n.t("admin.could_not_read_the_report_analysis_try_again"));
    }
    const element=document.createElement('div');
    element.append(chatNode('p','analysis-summary',result.summary));
    const cards=chatNode('div','analysis-reports');
    const reports=[...result.reports].sort((a,b)=>chatPriorities[a.priority].rank-chatPriorities[b.priority].rank);
    const canApprove = reports.length && typeof result.proposal_token === 'string';
    const choices = new Map();
    const localeRefreshers=[];
    for(const report of reports){
        const card=chatNode('article',`analysis-report priority-${report.priority}`);
        const heading=chatNode('div','analysis-report-heading');
        const link=chatNode('a','analysis-id report-link',`#${report.id}`);
        link.href='#/reports/'+report.id;
        heading.append(link,chatLabel('span',`priority-badge priority-${report.priority}`,'admin.'+report.priority));
        card.append(heading,chatNode('h4','',report.title||I18n.t('resident.report_number',{id:report.id})));
        if (canApprove) {
            const choice = chatNode('label', 'priority-choice-label');
            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.className = 'priority-choice';
            checkbox.checked = true;
            checkbox.dataset.reportId = String(report.id);
            checkbox.dataset.i18nLabel='admin.approve_number';checkbox.dataset.i18nParams=JSON.stringify({id:report.id});
            checkbox.setAttribute('aria-label', I18n.t('admin.approve_number',{id:report.id}));
            const text = chatLabel('span','','admin.approve_this_suggestion');
            choice.append(checkbox, text);
            card.append(choice);
            choices.set(report.id, {checkbox, text, card});
        }
        const details=chatNode('dl','analysis-details');
        const snapshot=state.reports.find(item=>item.id===report.id);
        const categoryKey=snapshot?.category_key && report.category===snapshot.category_name?'category.'+snapshot.category_key:null;
        const statusKey=({'Nowe':'status.new','W toku':'status.in_progress','Rozwiązane':'status.resolved','Odrzucone':'status.rejected'})[report.status];
        for(const [label,value,valueKey] of [
            ['resident.category',report.category,categoryKey],['resident.address',report.address,null],
            ['resident.status',localizedStatus(report.status),statusKey],['admin.saved_priority',reportPriorityLabel(report.current_priority),'admin.'+reportPriority(report.current_priority)]]){
            const row=chatNode('div','');
            row.append(chatLabel('dt','',label),valueKey?chatLabel('dd','',valueKey):chatNode('dd','',value||I18n.t('resident.no_data')));
            details.append(row);
        }
        card.append(details,chatNode('p','analysis-reason',report.reason));
        if(Array.isArray(report.similar_to)&&report.similar_to.length){
            const related=chatNode('p','analysis-related');related.append(chatLabel('span','','admin.similar_reports_f8ee8b'));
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
        element.append(chatLabel('p','analysis-note','admin.select_the_suggestions_you_approve_other_priorities_will_remain_unchanged'));
    }
    element.append(cards);
    if (canApprove) {
        const approved = new Set();
        let busy = false;
        const selectionBar = chatNode('div', 'priority-selection-toolbar');
        const summary = chatNode('p', 'priority-selection-summary');
        summary.setAttribute('role', 'status');
        const toggles = chatNode('div', 'priority-selection-toggles');
        const selectAll = chatLabel('button','link priority-select-all','admin.select_all');
        const clearAll = chatLabel('button','link priority-clear-all','admin.clear_selection');
        selectAll.type = clearAll.type = 'button';
        toggles.append(selectAll, clearAll);
        selectionBar.append(summary, toggles);
        cards.before(selectionBar);
        const actions = chatNode('div', 'priority-apply-actions');
        const saveButtons = chatNode('div', 'priority-save-buttons');
        const selectedButton = chatNode('button', 'primary priority-apply');
        const allButton = chatNode('button', 'ghost priority-apply-all');
        selectedButton.type = allButton.type = 'button';
        const feedback = chatLabel('p','priority-apply-feedback','admin.this_suggestion_is_valid_for_30_minutes');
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
                I18n.text(choice.text,saved?'admin.priority_saved':'admin.approve_this_suggestion');
                choice.card.classList.toggle('priority-approved', saved);
            }
            I18n.text(summary,'admin.selection_summary',{saved:I18n.number(approved.size),total:I18n.number(reports.length),selected:I18n.number(selected)});
            selectedButton.disabled = busy || !selected;
            allButton.disabled = busy || !remaining;
            selectAll.disabled = clearAll.disabled = busy || !remaining;
            selectedButton.textContent = remaining ? I18n.t('admin.save_selected',{count:I18n.number(selected)}) : I18n.t("admin.priorities_saved");
            allButton.textContent = remaining ? I18n.t('admin.save_all',{count:I18n.number(remaining)}) : I18n.t("admin.all_saved");
        }
        async function approve(reportIds) {
            if (busy || !reportIds.length) return;
            busy = true;
            updateControls();
            I18n.text(feedback,'admin.saving_priorities');
            feedback.classList.remove('priority-apply-error');
            try {
                // A separate endpoint makes an older backend fail safely instead
                // of ignoring this selection and applying the entire proposal.
                const response = await api('/api/ai/priorities/apply-selected', {
                    proposal_token: result.proposal_token, report_ids: reportIds,
                });
                const saved = await response.json();
                if (!response.ok) throw Object.assign(new Error(saved.error || I18n.t("admin.could_not_save_priorities")),{translationKey:saved.error_code,translationParams:saved.error_params});
                if (!Array.isArray(saved.approved_ids)) throw new Error(I18n.t("admin.could_not_read_the_save_confirmation"));
                for (const id of saved.approved_ids) if (choices.has(id)) approved.add(id);
                I18n.text(feedback,saved.already_applied?'admin.these_suggestions_were_already_saved_later_changes_were_preserved':'admin.saved_count',{count:I18n.number(saved.newly_applied_count)});
                await load();
            } catch (error) {
                I18n.text(feedback,error.translationKey || (error instanceof TypeError?'resident.cannot_connect_to_the_application_try_again':'admin.could_not_save_priorities'),error.translationParams || {});
                feedback.classList.add('priority-apply-error');
            } finally {
                busy = false;
                updateControls();
            }
        }
        localeRefreshers.push(updateControls);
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
    const refresh=()=>{if(element.isConnected)localeRefreshers.forEach(callback=>callback());};
    document.addEventListener('cityreport:languagechange',refresh);
    return {node:element,transcript,dispose:()=>document.removeEventListener('cityreport:languagechange',refresh)};
}
function resetChat(){
    if(chatBusy)return;
    chatHistory=[];
    chatRetry=null;
    chatSurfaceDisposers.splice(0).forEach(dispose=>dispose());
    $('#chat-messages').replaceChildren();
    const welcome=addChatMessage('bot',chatWelcome(),{key:'admin.cityreport_assistant'});
    I18n.text(welcome.querySelector('p'),'admin.hello_i_can_see_all_reports_with_their_descriptions_addresses_categories_an');
    delete $('#chat-status').dataset.time;delete $('#chat-status').dataset.count;
    I18n.text($('#chat-status'),'admin.each_question_uses_the_latest_data_from_all_reports');
    $('#chat-input').focus();
}
async function sendChat(message,mode='chat',reportIds){
    if(chatBusy||state.user?.role!=='Administrator')return;
    const input=$('#chat-input');
    const question=message.trim();
    if(!question)return;
    if(question.length>2000){toast(I18n.t("admin.a_question_can_contain_up_to_2000_characters"));return}
    chatBusy=true;
    $$('#chat-form button,[data-chat-prompt],#chat-reset').forEach(button=>button.disabled=true);
    input.disabled=true;
    addChatMessage('user',question);
    input.value='';
    const pending=addChatMessage('bot',mode==='prioritize'?I18n.t("admin.suggesting_priorities_for_unresolved_reports"):I18n.t("admin.analysing_current_reports"),{key:'admin.cityreport_assistant'});
    I18n.text(pending.querySelector('p'),mode==='prioritize'?'admin.suggesting_priorities_for_unresolved_reports':'admin.analysing_current_reports');
    $('#chat-messages').setAttribute('aria-busy','true');
    try{
        const response=await api('/api/ai/chat',{message:question,history:chatHistory.slice(-12),mode,ui:'a2ui',...(reportIds?{report_ids:reportIds}:{})});
        if(response.status===401)throw new Error(I18n.t("admin.your_session_expired_sign_in_again"));
        let result;
        try{result=await response.json()}catch{throw new Error(I18n.t("admin.the_server_returned_an_invalid_response_try_again"))}
        if(!result||typeof result!=='object')throw new Error(I18n.t("admin.the_server_returned_an_invalid_response_try_again"));
        if(!response.ok)throw new Error(result.error||I18n.t("admin.could_not_get_a_response"));
        pending.remove();
        let answer;
        const analysis=['prioritize','similar'].includes(result.mode||mode);
        if(result.a2ui || analysis){
            const reply=result.a2ui ? renderChatSurface(result.a2ui) : renderChatAnalysis(result);
            answer=reply.transcript;
            const element=addChatMessage('bot',reply.node,result.mode==='map'?{key:'admin.cityreport_assistant'}:{key:'admin.assistant_model',params:{model:result.model}});
            if(reply.dispose)chatSurfaceDisposers.push(reply.dispose);
            element.classList.add(analysis ? 'analysis-message' : 'formatted-message');
            reply.mount?.();
            if(analysis)element.scrollIntoView({block:'start'});
        }
        else{
            if(typeof result.answer!=='string'||!result.answer.trim())throw new Error(I18n.t("admin.the_model_returned_no_response_try_again"));
            answer=result.answer;
            addChatMessage('bot',answer,{key:'admin.assistant_model',params:{model:result.model}},true);
        }
        chatHistory.push({role:'user',content:question},{role:'assistant',content:answer.slice(0,6000)});
        chatHistory=chatHistory.slice(-12);
        chatRetry=null;
        $('#chat-status').dataset.limited=result.context_limited?'1':'0';$('#chat-status').dataset.available=result.available_report_count;
        delete $('#chat-status').dataset.i18n;
        $('#chat-status').dataset.time=result.context_updated_at;$('#chat-status').dataset.count=result.report_count;
        $('#chat-status').textContent=(result.context_limited?I18n.t('performance.ai_limited',{count:I18n.number(result.report_count),total:I18n.number(result.available_report_count)})+' ':'')+I18n.t('admin.analysis_status',{count:I18n.number(result.report_count),date:I18n.date(result.context_updated_at,{dateStyle:'short',timeStyle:'short'})});
    }catch(error){
        pending.remove();
        const message=error instanceof TypeError?I18n.t("admin.cannot_connect_to_the_application_check_your_connection_and_try_again"):error.message;
        addChatMessage('bot',I18n.t('admin.assistant_retry',{message}), I18n.t("admin.could_not_answer"));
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
document.addEventListener('cityreport:languagechange',()=>{const status=$('#chat-status');if(status.dataset.time)status.textContent=(status.dataset.limited==='1'?I18n.t('performance.ai_limited',{count:I18n.number(Number(status.dataset.count)),total:I18n.number(Number(status.dataset.available))})+' ':'')+I18n.t('admin.analysis_status',{count:I18n.number(Number(status.dataset.count)),date:I18n.date(status.dataset.time,{dateStyle:'short',timeStyle:'short'})});});
document.addEventListener('cityreport:languagechange',()=>{adminReportCollator=new Intl.Collator(I18n.locale(),{numeric:true,sensitivity:'base'});load();});
load();



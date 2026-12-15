// CityReport receives a complete, single-use surface with each HTTP reply.
function renderChatSurface(messages) {
    const invalid = () => new Error(CityReportI18n.t("admin.could_not_display_the_response_interface"));
    if (!Array.isArray(messages) || messages.length !== 2 ||
        messages.some(message => message?.version !== 'v0.9.1')) throw invalid();
    const surface = messages[0].createSurface;
    const update = messages[1].updateComponents;
    if (surface?.catalogId !== 'urn:cityreport:chat:v1' || !surface.surfaceId ||
        update?.surfaceId !== surface.surfaceId || !Array.isArray(update.components)) throw invalid();

    const components = new Map(update.components.map(component => [component.id, component]));
    const root = components.get('root');
    if (root?.component === 'PriorityReview') return renderChatAnalysis(root.proposal);
    if (root?.component !== 'Column' || !Array.isArray(root.children)) throw invalid();

    const node = document.createElement('div');
    node.className = 'chat-surface';
    const paragraphs = [];
    const disposers = [];
    const mounts = [];
    for (const id of root.children) {
        const child = components.get(id);
        if (child?.component === 'Markdown' && typeof child.text === 'string') {
            if(['admin.map_intro','admin.map_empty_intro'].includes(child.translationKey)){
                const paragraph=document.createElement('p');CityReportI18n.text(paragraph,child.translationKey);node.append(paragraph);
            }else node.append(renderChatText(child.text));
            paragraphs.push(child.text);
        } else if (child?.component === 'ReportLink' && Number.isSafeInteger(child.reportId) && child.reportId > 0) {
            const link = document.createElement('a');
            link.className = 'chat-report-link';
            link.href = '#/reports/' + child.reportId;
            const title = document.createElement('strong');
            title.textContent = '#' + child.reportId + ' · ' + (child.title || CityReportI18n.t("resident.report"));
            const status = document.createElement('span');
            status.textContent = localizedStatus(child.status);
            link.append(title, status);
            node.append(link);
        } else if (child?.component === 'ReportMap' && Array.isArray(child.reports) &&
            child.reports.every(report => report && Number.isSafeInteger(report.id) && report.id > 0)) {
            const view = renderChatMap(child.reports);
            node.append(view.node);
            disposers.push(view.dispose);
            mounts.push(view.mount);
        } else {
            throw invalid();
        }
    }
    return {node, transcript: paragraphs.join('\n\n'),
        mount: () => mounts.forEach(mount => mount()),
        dispose: () => disposers.forEach(dispose => dispose())};
}

function renderChatMap(reports) {
    const node = document.createElement('section');
    node.className = 'chat-map-card';
    const mapped = reports.filter(hasReportPoint);
    const missing = reports.filter(report => !hasReportPoint(report));
    const summary = document.createElement('p');
    summary.className = 'chat-map-summary';
    CityReportI18n.text(summary,'admin.map_summary',{mapped:CityReportI18n.number(mapped.length),total:CityReportI18n.number(reports.length)});
    node.append(summary);
    const localeRefreshers=[];
    const refresh=()=>{if(node.isConnected)localeRefreshers.forEach(callback=>callback());};
    document.addEventListener('cityreport:languagechange',refresh);
    let map;
    let disposed = false;
    const dispose = () => { document.removeEventListener('cityreport:languagechange',refresh);disposed = true; if (map) { map.remove(); map = null; } };
    let mount = () => {};

    function appendReports(titleKey, items, className) {
        const section = document.createElement('section');
        section.className = 'chat-map-reports ' + className;
        const heading = document.createElement('h4');
        const renderHeading=()=>{heading.textContent=CityReportI18n.t(titleKey)+' ('+CityReportI18n.number(items.length)+')';};renderHeading();localeRefreshers.push(renderHeading);
        section.append(heading, reportMapList(items));
        node.append(section);
    }

    if (mapped.length) {
        const toolbar = document.createElement('div');
        toolbar.className = 'chat-map-toolbar';
        const fit = document.createElement('button');
        fit.type = 'button';
        fit.className = 'ghost';
        CityReportI18n.text(fit,'admin.fit_view');
        const cityLink = document.createElement('a');
        cityLink.href = '#/admin/map';
        CityReportI18n.text(cityLink,'admin.city_map_1c660b');
        toolbar.append(fit, cityLink);
        const container = document.createElement('div');
        container.className = 'chat-report-map';
        container.setAttribute('role', 'region');
        container.dataset.i18nLabel='admin.report_map_in_conversation';
        container.setAttribute('aria-label', CityReportI18n.t("admin.report_map_in_conversation"));
        const error = document.createElement('p');
        error.className = 'chat-map-error';
        error.setAttribute('role', 'status');
        error.hidden = true;
        CityReportI18n.text(error,'admin.map_unavailable_addresses_and_report_details_are_listed_below');
        node.append(toolbar, container, error);
        mount = () => {
            if (map || disposed || !node.isConnected) return;
            error.hidden = true;
            map = createReportMap(container, error, {scrollWheelZoom: false});
            const markers = L.featureGroup().addTo(map);
            const groups = new Map();
            for (const report of mapped) {
                const key = report.latitude + ',' + report.longitude;
                if (!groups.has(key)) groups.set(key, []);
                groups.get(key).push(report);
            }
            for (const group of groups.values()) {
                const first = group[0];
                const title = group.length === 1 ? '#' + first.id + ' ' + first.title
                    : CityReportI18n.t('admin.map_group',{count:CityReportI18n.number(group.length)});
                const marker=L.marker([first.latitude, first.longitude], {
                    title, alt: title, icon: createReportIcon(first.status, group.length),
                }).addTo(markers).bindPopup(() => reportMapList(group), {maxHeight: 250});
                const refreshMarker=()=>{
                    const label=group.length===1 ? '#'+first.id+' '+first.title
                        : CityReportI18n.t('admin.map_group',{count:CityReportI18n.number(group.length)});
                    const icon=marker.getElement();
                    if(icon){icon.setAttribute('title',label);icon.setAttribute('alt',label);icon.setAttribute('aria-label',label);}
                };
                refreshMarker();localeRefreshers.push(refreshMarker);
            }
            const fitBounds = () => map.fitBounds(markers.getBounds(), {padding: [32, 40], maxZoom: 16, animate: false});
            fit.onclick = fitBounds;
            fitBounds();
            container.scrollIntoView({block: 'nearest'});
        };
        appendReports('admin.reports_on_the_map', mapped, 'chat-map-located');
    } else {
        const empty = document.createElement('p');
        empty.textContent = reports.length ? CityReportI18n.t("admin.the_selected_reports_have_no_saved_coordinates") : CityReportI18n.t("dashboard.empty");
        node.append(empty);
    }
    if (missing.length) {
        appendReports('admin.reports_without_map_coordinates', missing, 'chat-map-missing');
    }
    return {node, mount, dispose};
}

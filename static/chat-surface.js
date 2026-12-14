// CityReport receives a complete, single-use surface with each HTTP reply.
function renderChatSurface(messages) {
    const invalid = () => new Error('Nie udało się odczytać interfejsu odpowiedzi.');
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
    for (const id of root.children) {
        const child = components.get(id);
        if (child?.component === 'Markdown' && typeof child.text === 'string') {
            node.append(renderChatText(child.text));
            paragraphs.push(child.text);
        } else if (child?.component === 'ReportLink' && Number.isSafeInteger(child.reportId) && child.reportId > 0) {
            const link = document.createElement('a');
            link.className = 'chat-report-link';
            link.href = '#/reports/' + child.reportId;
            const title = document.createElement('strong');
            title.textContent = '#' + child.reportId + ' · ' + (child.title || 'Zgłoszenie');
            const status = document.createElement('span');
            status.textContent = child.status;
            link.append(title, status);
            node.append(link);
        } else if (child?.component === 'ReportMap' && Array.isArray(child.reports) &&
            child.reports.every(report => report && Number.isSafeInteger(report.id) && report.id > 0)) {
            const view = renderChatMap(child.reports);
            node.append(view.node);
            disposers.push(view.dispose);
        } else {
            throw invalid();
        }
    }
    return {node, transcript: paragraphs.join('\n\n'), dispose: () => disposers.forEach(dispose => dispose())};
}

function renderChatMap(reports) {
    const node = document.createElement('section');
    node.className = 'chat-map-card';
    const mapped = reports.filter(hasReportPoint);
    const missing = reports.filter(report => !hasReportPoint(report));
    const summary = document.createElement('p');
    summary.className = 'chat-map-summary';
    summary.textContent = 'Na mapie ' + mapped.length + ' z ' + reports.length + ' zgłoszeń.';
    node.append(summary);
    let map;
    const dispose = () => { if (map) { map.remove(); map = null; } };

    if (mapped.length) {
        const details = document.createElement('details');
        details.className = 'chat-map-disclosure';
        const toggle = document.createElement('summary');
        toggle.textContent = 'Otwórz mapę zgłoszeń';
        const toolbar = document.createElement('div');
        toolbar.className = 'chat-map-toolbar';
        const fit = document.createElement('button');
        fit.type = 'button';
        fit.className = 'ghost';
        fit.textContent = 'Dopasuj widok';
        const cityLink = document.createElement('a');
        cityLink.href = '#/admin/map';
        cityLink.textContent = 'Mapa miasta ↗';
        toolbar.append(fit, cityLink);
        const container = document.createElement('div');
        container.className = 'chat-report-map';
        container.setAttribute('role', 'region');
        container.setAttribute('aria-label', 'Mapa zgłoszeń w rozmowie');
        const error = document.createElement('p');
        error.className = 'chat-map-error';
        error.setAttribute('role', 'status');
        error.hidden = true;
        error.textContent = 'Nie udało się wczytać mapy. Adresy i szczegóły zgłoszeń znajdziesz na liście poniżej.';
        details.append(toggle, toolbar, container, error);
        node.append(details);
        details.addEventListener('toggle', () => {
            if (!details.open) { dispose(); return; }
            if (map || !node.isConnected) return;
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
                    : 'Zgłoszenia w tym miejscu (' + group.length + ')';
                L.marker([first.latitude, first.longitude], {
                    title, alt: title, icon: createReportIcon(first.status, group.length),
                }).addTo(markers).bindPopup(() => reportMapList(group), {maxHeight: 250});
            }
            const fitBounds = () => map.fitBounds(markers.getBounds(), {padding: [32, 40], maxZoom: 16, animate: false});
            fit.onclick = fitBounds;
            fitBounds();
            container.scrollIntoView({block: 'nearest'});
        });
        const list = document.createElement('details');
        const heading = document.createElement('summary');
        heading.textContent = 'Lista zgłoszeń na mapie (' + mapped.length + ')';
        list.append(heading, reportMapList(mapped));
        node.append(list);
    } else {
        const empty = document.createElement('p');
        empty.textContent = reports.length ? 'Wybrane zgłoszenia nie mają zapisanych współrzędnych.' : 'Brak zgłoszeń.';
        node.append(empty);
    }
    if (missing.length) {
        const list = document.createElement('details');
        const heading = document.createElement('summary');
        heading.textContent = 'Zgłoszenia bez położenia na mapie (' + missing.length + ')';
        list.append(heading, reportMapList(missing));
        node.append(list);
    }
    return {node, dispose};
}

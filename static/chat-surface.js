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
        } else {
            throw invalid();
        }
    }
    return {node, transcript: paragraphs.join('\n\n')};
}

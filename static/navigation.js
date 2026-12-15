(() => {
    const content = document.querySelector('#navigation-content');
    const toggle = document.querySelector('#navigation-toggle');
    if (!content || !toggle) return;
    const compact = window.matchMedia('(max-width: 1050px)');
    const label = toggle.querySelector('span');
    let expanded = false;

    function render() {
        const open = !compact.matches || expanded;
        const restoreFocus = !open && content.contains(document.activeElement);
        content.hidden = !open;
        toggle.setAttribute('aria-expanded', String(open));
        const action = open ? CityReportI18n.t("resident.close_navigation_menu") : CityReportI18n.t("resident.open_navigation_menu");
        toggle.setAttribute('aria-label', action);
        toggle.title = action;
        label.textContent = compact.matches && expanded ? CityReportI18n.t("resident.close_menu") : CityReportI18n.t("resident.menu");
        if (restoreFocus) toggle.focus();
    }

    function close() {
        expanded = false;
        render();
    }

    toggle.addEventListener('click', () => {
        expanded = !expanded;
        render();
    });
    compact.addEventListener('change', close);
    content.addEventListener('click', event => {
        if (compact.matches && event.target.closest('[data-view], [data-action]')) close();
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && compact.matches && expanded) {
            event.preventDefault();
            close();
            toggle.focus();
        }
    });
    window.addEventListener('hashchange', close);
    CityReportI18n.ready.then(render);
    document.addEventListener('cityreport:languagechange', render);
})();

/* Layout interactions and report-derived dashboard content. */
(() => {
    let snapshot;
    const search = document.querySelector('#workspace-search');
    const results = document.querySelector('#workspace-search-results');
    const descriptions = {
        settings:'settings.description',
        admin: 'resident.everything_happening_in_your_city_in_one_place',
        'admin-reports': 'admin.browse_reports_filter_cases_and_update_statuses_and_priorities',
        'admin-map': 'admin.view_report_locations_and_problems_across_the_city',
        'admin-audit': 'admin.browse_recorded_actions_and_changes',
        home: 'resident.follow_your_reports_and_help_improve_your_neighbourhood',
        'resident-reports': 'resident.browse_your_reports_filter_results_and_view_their_history',
        city: 'admin.correspondence_arrangements_and_progress_of_city_services',
        ai: 'admin.ask_about_reports_analyse_similar_problems_and_set_priorities',
        detail: 'resident.report_details_location_and_current_status',
    };

    function updateHeading() {
        const page = document.body.dataset.view || (snapshot?.user.role === 'Administrator' ? 'admin' : 'home');
        document.querySelector('#page-description').textContent = CityReportI18n.t(descriptions[page]);
        document.querySelector('#workspace-date').textContent = new Intl.DateTimeFormat(
            CityReportI18n.locales[CityReportI18n.locale()], {day:'numeric', month:'long', year:'numeric'}
        ).format(new Date());
    }

    let searchRequest;
    async function renderSearch() {
        searchRequest?.abort();searchRequest=new AbortController();const signal=searchRequest.signal;
        const query = search.value.trim().toLocaleLowerCase(CityReportI18n.locale());
        results.replaceChildren();
        if (!query || !snapshot) { results.hidden = true; return; }
        let matches;
        try{
            const response=await fetch('/api/reports/search?q='+encodeURIComponent(query),{signal,headers:CityReportI18n.headers()});
            if(!response.ok)throw new Error();matches=(await response.json()).reports;if(signal.aborted)return;
        }catch(error){if(!signal.aborted){results.hidden=false;results.textContent=CityReportI18n.t('resident.could_not_load_reports_try_again');}return;}
        for (const report of matches) {
            const link = document.createElement('a');
            link.href = '#/reports/' + report.id;
            link.textContent = '#' + report.id + ' ' + report.title;
            const address = document.createElement('small');
            address.textContent = report.address;
            link.append(address);
            results.append(link);
        }
        if (!matches.length) {
            const empty = document.createElement('p');
            empty.textContent = CityReportI18n.t("resident.no_reports_found");
            results.append(empty);
        }
        results.hidden = false;
    }

    function renderActivity(reports,summary) {
        const end = new Date();
        end.setUTCHours(0, 0, 0, 0);
        const days = Array.from({length:14}, (_, index) => {
            const date = new Date(end);
            date.setUTCDate(date.getUTCDate() - 13 + index);
            return {date, count:0};
        });
        for (const report of reports) {
            const date = new Date(report.created_at);
            date.setUTCHours(0, 0, 0, 0);
            const bucket = days.find(day => day.date.getTime() === date.getTime());
            if (bucket) bucket.count++;
        }
        if(summary){for(const day of days){day.count=summary.days.find(item=>item.day===day.date.getUTCFullYear()+'-'+String(day.date.getUTCMonth()+1).padStart(2,'0')+'-'+String(day.date.getUTCDate()).padStart(2,'0'))?.amount || 0;}}
        document.querySelector('#activity-total').textContent = CityReportI18n.number(days.reduce((sum, day) => sum + day.count, 0));
        const max = Math.max(2, ...days.map(day => day.count));
        const points = days.map((day, i) => [34 + i * (492 / 13), 133 - day.count / max * 110]);
        const line = points.map(([x, y], i) => (i ? 'L' : 'M') + x.toFixed(2) + ',' + y.toFixed(2)).join(' ');
        const ticks = [0, Math.ceil(max / 2), max].filter((value, i, all) => all.indexOf(value) === i);
        const labels = days.filter((_, i) => [0, 4, 9, 13].includes(i)).map(day => {
            const i = days.indexOf(day);
            return '<text x="' + points[i][0] + '" y="157" text-anchor="middle" class="chart-axis">'
                + CityReportI18n.date(day.date,{day:'numeric',month:'short',timeZone:'UTC'}) + '</text>';
        }).join('');
        document.querySelector('#activity-chart').innerHTML =
            '<svg viewBox="0 0 550 175" role="img" aria-labelledby="activity-chart-description">'
            + '<title id="activity-chart-description">'+esc(CityReportI18n.t('admin.chart_description'))
            + days.map(day => CityReportI18n.date(day.date,{timeZone:'UTC'}) + ': ' + day.count).join(', ') + '</title>'
            + '<defs><linearGradient id="activity-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#2f80ed" stop-opacity=".16"/><stop offset="100%" stop-color="#2f80ed" stop-opacity=".01"/></linearGradient></defs>'
            + ticks.map(tick => { const y = 133 - tick / max * 110; return '<path d="M34 ' + y + 'H526" class="chart-grid"/><text x="20" y="' + (y + 3) + '" text-anchor="end" class="chart-axis">' + tick + '</text>'; }).join('')
            + '<path d="' + line + ' L526,133 L34,133 Z" class="chart-area"/>'
            + '<path d="' + line + '" class="chart-line"/>'
            + points.map(([x,y], i) => '<circle cx="' + x + '" cy="' + y + '" r="3" class="chart-dot"><title>' + days[i].count + '</title></circle>').join('')
            + labels + '</svg>';
    }

    window.renderWorkspace = data => {
        snapshot = data;
        updateHeading();
        if (data.user.role !== 'Administrator') return;
        document.querySelector('#nav-report-count').textContent = data.metrics.reports;
        renderActivity(data.reports,data.admin_summary);
        document.querySelector('#latest-reports').innerHTML = [...(data.admin_summary?.latest || data.reports)]
            .sort((a,b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id - a.id)
            .slice(0, 5).map(report =>
                `<a class="latest-report" href="#/reports/${report.id}"><span class="latest-icon" aria-hidden="true">#${report.id}</span><span class="latest-copy"><span class="latest-title">${esc(report.title)}</span><small>${esc(report.address)}</small></span><span class="${statusBadgeClass(report.status)}">${esc(report.status_label ?? report.status)}</span></a>`
            ).join('') || '<p class="empty"><span data-i18n="admin.no_reports_yet">Nie ma jeszcze zgłoszeń.</span></p>';
        renderSearch();
    };

    search.addEventListener('input', renderSearch);
    search.addEventListener('focus', () => { if (search.value) renderSearch(); });
    search.addEventListener('keydown', event => {
        if (event.key === 'ArrowDown') { results.querySelector('a')?.focus(); event.preventDefault(); }
        if (event.key === 'Escape') results.hidden = true;
    });
    results.addEventListener('keydown', event => {
        if (event.key === 'Escape') { results.hidden = true; search.focus(); }
    });
    document.addEventListener('click', event => {
        if (!event.target.closest('.workspace-search')) results.hidden = true;
    });
    results.addEventListener('click', () => { results.hidden = true; search.value = ''; });
    document.addEventListener('cityreport:viewchange', updateHeading);
    let searchDelay;
    for (const id of ['report-query', 'report-status-filter']) {
        document.getElementById(id).addEventListener(id === 'report-query' ? 'input' : 'change', () => {clearTimeout(searchDelay);searchDelay=setTimeout(refreshOverview,id==='report-query'?250:0);});
    }
    updateHeading();
})();

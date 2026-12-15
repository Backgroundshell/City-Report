/* Shared plain-text translations; no catalog value is trusted HTML. */
(() => {
    'use strict';
    const locales = Object.freeze({pl:'pl-PL', en:'en-GB', uk:'uk-UA'});
    const supported = value => Object.hasOwn(locales, value);
    const normalize = value => supported(value) ? value : 'pl';
    function translate(catalogs, language, key, params = {}, count) {
        const selected = catalogs[normalize(language)] || {};
        const used = Object.hasOwn(selected, key) ? normalize(language) : 'pl';
        let value = Object.hasOwn(selected, key) ? selected[key]
            : Object.hasOwn(catalogs.pl || {}, key) ? catalogs.pl[key] : key;
        if (typeof value === 'object' && value !== null) {
            if (!Number.isFinite(count)) throw new TypeError('Plural count must be finite.');
            value = value[new Intl.PluralRules(locales[used]).select(count)] ?? value.other;
        }
        const arguments_ = {...params};
        if (count !== undefined) arguments_.count = new Intl.NumberFormat(locales[used]).format(count);
        return String(value).replace(/\{(\w+)\}/g, (original, name) =>
            Object.hasOwn(arguments_, name) ? String(arguments_[name]) : original);
    }
    const formatNumber = (value, language, options = {}) =>
        new Intl.NumberFormat(locales[normalize(language)], options).format(value);
    function formatDate(value, language, options = {}) {
        const date = value instanceof Date ? value : new Date(value);
        return Number.isNaN(date.getTime()) ? '' : new Intl.DateTimeFormat(locales[normalize(language)], options).format(date);
    }
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = {translate, formatNumber, formatDate, locales};
    }
    if (typeof document === 'undefined') return;
    const storageKey = 'cityreport.language';
    let choice = {locale:'pl', explicit:false};
    try {
        const saved = JSON.parse(localStorage.getItem(storageKey));
        if (saved && supported(saved.locale)) choice = {locale:saved.locale, explicit:saved.explicit === true};
    } catch { /* Storage restrictions retain the Polish default. */ }
    let currentUser;
    const guestSyncAttempted = new Set();
    const catalogs = {};
    const t = (key, params = {}, count) => translate(catalogs, choice.locale, key, params, count);
    function persist() {
        try { localStorage.setItem(storageKey, JSON.stringify(choice)); } catch { /* Runtime choice still works. */ }
    }
    function render(root = document) {
        if (root === document) document.documentElement.lang = choice.locale;
        for (const element of root.querySelectorAll('[data-i18n]')) {
            let params={};
            try { params=JSON.parse(element.dataset.i18nParams || '{}'); } catch { /* Plain labels need no arguments. */ }
            element.textContent = t(element.dataset.i18n,params);
        }
        for (const [attribute, dataset] of [['placeholder','i18nPlaceholder'],['aria-label','i18nLabel'],['title','i18nTitle'],['alt','i18nAlt'],['data-chat-prompt','i18nPrompt']]) {
            for (const element of root.querySelectorAll('[data-' + dataset.replace(/[A-Z]/g, c => '-' + c.toLowerCase()) + ']')) {
                let params={};
                try { params=JSON.parse(element.dataset.i18nParams || '{}'); } catch { /* Plain attributes need no arguments. */ }
                element.setAttribute(attribute, t(element.dataset[dataset],params));
            }
        }
        for (const select of root.querySelectorAll('[data-language-select]')) select.value = choice.locale;
    }
    function text(element,key,params={}) {
        element.dataset.i18n=key;
        element.dataset.i18nParams=JSON.stringify(params);
        element.textContent=t(key,params);
    }
    function apply(language, explicit, notify = true) {
        const changed = choice.locale !== language;
        choice = {locale:language, explicit};
        persist(); render();
        if (notify && changed) document.dispatchEvent(new CustomEvent('cityreport:languagechange', {detail:{locale:language}}));
    }
    async function save(language) {
        try {
            const response = await fetch('/api/preferences/language', {
                method:'POST', headers:{'Content-Type':'application/json','X-CityReport-Language':language},
                body:JSON.stringify({locale:language}),
            });
            if (!response.ok) throw new Error('Preference unavailable');
            const result = await response.json();
            if (currentUser) Object.assign(currentUser, result);
        } catch { throw new Error(t('language.save_error')); }
    }
    function showError(message) {
        const output = document.querySelector('[data-language-error]');
        if (output) { output.textContent = message; output.hidden = !message; }
    }
    const ready = Promise.all(Object.keys(locales).map(async language => {
        try {
            const response = await fetch('/locales/' + language + '.json?v=46');
            if (!response.ok) throw new Error('Catalog unavailable');
            catalogs[language] = await response.json();
        } catch { catalogs[language] = {}; }
    })).then(() => {
        // An unavailable language never makes authentication/application loading fail.
        if (!Object.keys(catalogs[choice.locale]).length) choice = {locale:'pl', explicit:false};
        if (Object.keys(catalogs.pl).length) render();
        else document.documentElement.lang = 'pl';
    });
    async function setLanguage(language) {
        if (!supported(language)) throw new RangeError('Unsupported language.');
        await ready;
        showError('');
        if (currentUser) await save(language);
        apply(language, true);
    }
    async function syncUser(user) {
        await ready;
        currentUser = user;
        window.CityReportTheme?.syncUser(user);
        if (user.locale_explicit) apply(normalize(user.locale), true, false);
        else if (choice.explicit) {
            // Optional preference persistence must never block authentication.
            if (!guestSyncAttempted.has(user.id)) {
                guestSyncAttempted.add(user.id);
                try { await save(choice.locale); } catch (error) { showError(error.message); }
            }
            apply(choice.locale, true, false);
        }
        else apply(normalize(user.locale), false, false);
        return choice.locale;
    }
    document.addEventListener('change', event => {
        if (!event.target.matches('[data-language-select]')) return;
        const previous = choice.locale;
        event.target.disabled = true;
        setLanguage(event.target.value).catch(error => {
            event.target.value = previous;
            showError(error.message);
        }).finally(() => { event.target.disabled = false; });
    });
    window.CityReportI18n = {
        ready, t, text, render, setLanguage, syncUser, supported, locales,
        locale:() => choice.locale, explicit:() => choice.explicit,
        number:(value, options) => formatNumber(value, choice.locale, options),
        date:(value, options) => formatDate(value, choice.locale, options),
        headers:() => ({'X-CityReport-Language':choice.locale}),
    };
})();

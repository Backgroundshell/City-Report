function createLocationPicker(modal, setAddressBusy) {
    const address = modal.querySelector('#location-address');
    const searchHint = () => CityReportI18n.t('resident.e_g_d_uga_7_krak_w');
    const search = modal.querySelector('#location-search');
    const gps = modal.querySelector('#location-gps');
    const results = modal.querySelector('#location-results');
    const status = modal.querySelector('#location-status');
    const container = modal.querySelector('#location-map');
    const tileError = modal.querySelector('#tile-error');
    const map = createReportMap(container, tileError).setView(krakowCenter, 13);

    let marker;
    let selected;
    let pending;

    function resetSelection() {
        pending?.abort();
        address.placeholder = searchHint();
        setAddressBusy(false);
        pending = new AbortController();
        results.replaceChildren();
        marker?.remove();
        marker = null;
        selected = null;
        search.disabled = !address.value.trim();
        gps.disabled = false;
        status.textContent = '';delete status.dataset.i18n;delete status.dataset.i18nParams;
        return pending.signal;
    }

    function placeMarker(latlng, label, center) {
        selected = {latitude: latlng.lat, longitude: latlng.lng, address: label};
        marker = L.marker(latlng, {icon: createReportIcon(), alt: CityReportI18n.t("resident.report_location"), keyboard: false}).addTo(map);
        if (center) map.setView(latlng, Math.max(map.getZoom(), 17), {animate: false});
    }

    async function lookup(method, data, signal) {
        const response = await api('/api/locations/' + method, data, signal);
        if (!response.ok) throw new Error();
        return (await response.json()).places;
    }

    async function selectPoint(latlng, label, center) {
        address.value = '';
        const signal = resetSelection();
        placeMarker(latlng, label, center);
        address.placeholder = CityReportI18n.t("resident.finding_address");
        CityReportI18n.text(status,"resident.finding_the_selected_point_s_address");
        setAddressBusy(true);
        try {
            const places = await lookup('reverse', selected, signal);
            if (signal.aborted) return;
            if (!places.length) {
                address.placeholder = CityReportI18n.t("resident.no_address_near_this_point");
                CityReportI18n.text(status,"resident.no_nearby_address_you_can_submit_the_selected_point");
                return;
            }
            const nearest = places[0].address;
            address.value = nearest;
            address.placeholder = searchHint();
            selected.address = nearest;
            search.disabled = false;
            const popup = document.createElement('span');
            popup.textContent = nearest;
            marker.bindPopup(popup).openPopup();
            CityReportI18n.text(status,'resident.nearest_address_value',{address:nearest});
        } catch {
            if (!signal.aborted) {
                address.placeholder = CityReportI18n.t("resident.could_not_find_the_address");
                CityReportI18n.text(status,"resident.could_not_find_the_address_you_can_submit_the_selected_point");
            }
        } finally {
            if (!signal.aborted) setAddressBusy(false);
        }
    }

    function selectAddress(place) {
        address.value = place.address;
        resetSelection();
        placeMarker(L.latLng(place.latitude, place.longitude), place.address, true);
        CityReportI18n.text(status,'resident.selected_address_value',{address:place.address});
    }

    async function searchAddress() {
        const query = address.value.trim();
        if (!query || search.disabled) return;
        const signal = resetSelection();
        search.disabled = true;
        CityReportI18n.text(status,"resident.searching_for_an_address");
        const center = map.getCenter().wrap();
        try {
            const places = await lookup('search', {query, latitude: center.lat, longitude: center.lng}, signal);
            if (signal.aborted) return;
            if (places.length === 1) {
                selectAddress(places[0]);
                return;
            }
            status.textContent = places.length ? CityReportI18n.t("resident.choose_an_address_from_the_list") : CityReportI18n.t("resident.address_not_found_add_the_town_or_select_a_point_on_the_map");
            for (const place of places) {
                const button = document.createElement('button');
                button.type = 'button';
                button.textContent = place.address;
                button.onclick = () => selectAddress(place);
                results.append(button);
            }
            results.firstElementChild?.focus();
        } catch {
            if (!signal.aborted) CityReportI18n.text(status,"resident.could_not_search_for_an_address_try_again_select_a_map_point_or_use_gps");
        } finally {
            if (!signal.aborted) search.disabled = false;
        }
    }

    search.disabled = true;
    search.onclick = searchAddress;
    address.oninput = resetSelection;
    address.onkeydown = event => {
        if (event.key === 'Enter') {
            event.preventDefault();
            searchAddress();
        }
    };
    map.on('click', event => selectPoint(event.latlng.wrap(), CityReportI18n.t("resident.selected_map_point"), false));
    container.addEventListener('keydown', event => {
        if (event.target === container && event.key === 'Enter') {
            event.preventDefault();
            selectPoint(map.getCenter().wrap(), CityReportI18n.t("resident.selected_map_point"), false);
        }
    });
    gps.onclick = () => {
        const signal = resetSelection();
        if (!window.isSecureContext || !navigator.geolocation) {
            CityReportI18n.text(status,"resident.gps_unavailable_search_for_an_address_or_select_a_map_point");
            return;
        }
        gps.disabled = true;
        CityReportI18n.text(status,"resident.finding_device_location");
        navigator.geolocation.getCurrentPosition(position => {
            if (signal.aborted) return;
            const coords = position.coords;
            selectPoint(L.latLng(coords.latitude, coords.longitude), CityReportI18n.t("resident.gps_location"), true);
        }, error => {
            if (signal.aborted) return;
            gps.disabled = false;
            const reason = error.code === 1 ? CityReportI18n.t("resident.location_permission_denied") : CityReportI18n.t("resident.could_not_find_your_location");
            status.textContent = reason + CityReportI18n.t("resident.search_for_an_address_or_select_a_map_point");
        }, {enableHighAccuracy: true, timeout: 12000, maximumAge: 0});
    };
    modal.addEventListener('close', () => {
        pending?.abort();
        map.remove();
    }, {once: true});

    return {
        selectedLocation() {
            if (!selected) {
                CityReportI18n.text(status,"resident.choose_a_search_result_select_a_map_point_or_use_gps");
                (results.firstElementChild || address).focus();
            }
            return selected;
        },
    };
}

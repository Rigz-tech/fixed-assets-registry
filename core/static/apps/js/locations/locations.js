// static/js/locations.js
document.addEventListener('DOMContentLoaded', function() {
    // District filter dependent on Province
    const provinceSelect = document.getElementById('id_province');
    const districtSelect = document.getElementById('id_district');
    const llgwardSelect = document.getElementById('id_llg_ward');
    
    if (provinceSelect) {
        provinceSelect.addEventListener('change', function() {
            const provinceId = this.value;
            if (provinceId) {
                fetch(`/locations/ajax/get-districts/?province_id=${provinceId}`)
                    .then(response => response.json())
                    .then(data => {
                        let options = '<option value="">---------</option>';
                        data.forEach(item => {
                            options += `<option value="${item.id}">${item.name}</option>`;
                        });
                        if (districtSelect) {
                            districtSelect.innerHTML = options;
                            // Trigger change event to update LLG Wards if needed
                            if (districtSelect.dispatchEvent) {
                                const event = new Event('change');
                                districtSelect.dispatchEvent(event);
                            }
                        }
                    });
            } else {
                if (districtSelect) districtSelect.innerHTML = '<option value="">---------</option>';
                if (llgwardSelect) llgwardSelect.innerHTML = '<option value="">---------</option>';
            }
        });
    }
    
    // LLGWard filter dependent on District
    if (districtSelect) {
        districtSelect.addEventListener('change', function() {
            const districtId = this.value;
            if (districtId) {
                fetch(`/locations/ajax/get-llgwards/?district_id=${districtId}`)
                    .then(response => response.json())
                    .then(data => {
                        let options = '<option value="">---------</option>';
                        data.forEach(item => {
                            options += `<option value="${item.id}">${item.name}</option>`;
                        });
                        if (llgwardSelect) {
                            llgwardSelect.innerHTML = options;
                        }
                    });
            } else {
                if (llgwardSelect) llgwardSelect.innerHTML = '<option value="">---------</option>';
            }
        });
    }
    
    // Trigger change events on page load if values are already selected
    if (provinceSelect && provinceSelect.value) {
        provinceSelect.dispatchEvent(new Event('change'));
    }
    if (districtSelect && districtSelect.value) {
        districtSelect.dispatchEvent(new Event('change'));
    }
});
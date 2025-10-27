$(document).ready(function() {
    // Province -> District dropdown
    $("#id_province").change(function() {
        const provinceId = $(this).val();
        const url = $("#district-form").attr("data-districts-url");
        
        $.ajax({
            url: url,
            data: {
                'province': provinceId
            },
            success: function(data) {
                $("#id_district").empty();
                $("#id_district").append('<option value="">Select District</option>');
                $.each(data, function(key, value) {
                    $("#id_district").append(
                        `<option value="${value.id}">${value.name}</option>`
                    );
                });
            }
        });
    });

    // District -> LLGWard dropdown
    $("#id_district").change(function() {
        const districtId = $(this).val();
        const url = $("#village-form").attr("data-llgwards-url");
        
        $.ajax({
            url: url,
            data: {
                'district': districtId
            },
            success: function(data) {
                $("#id_llg_ward").empty();
                $("#id_llg_ward").append('<option value="">Select LLG Ward</option>');
                $.each(data, function(key, value) {
                    $("#id_llg_ward").append(
                        `<option value="${value.id}">${value.name}</option>`
                    );
                });
            }
        });
    });
});
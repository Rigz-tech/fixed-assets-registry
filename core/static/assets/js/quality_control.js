$(document).ready(function() {
    $('.quality-control-btn').on('click', function() {
        var contractId = $(this).data('contract-id');
        var modalBody = $('#qualityControlModal .modal-body');
        
        // Clear previous content
        modalBody.html('<p>Loading...</p>');
        
        // Show the modal immediately
        $('#qualityControlModal').modal('show');
        
        $.ajax({
            url: '/check-quality-control/',  // Update this URL if needed
            data: {
                'contract_id': contractId
            },
            dataType: 'json',
            success: function(data) {
                if (data.exists) {
                    modalBody.html(
                        '<p>This contract has already been verified for Quality Control.</p>' +
                        '<button class="btn btn-secondary" data-dismiss="modal">Cancel</button>' +
                        '<a href="' + data.edit_url + '" class="btn btn-primary">Edit Quality Control</a>'
                    );
                } else {
                    $.get('/quality-control-form/', { 'contract_id': contractId }, function(formHtml) {
                        modalBody.html(formHtml);
                        initializeQualityControlForm();
                    });
                }
            },
            error: function() {
                modalBody.html('<p>Error loading quality control information. Please try again.</p>');
            }
        });
    });
});

function initializeQualityControlForm() {
    $('#qualityControlForm').on('submit', function(e) {
        e.preventDefault();
        $.ajax({
            url: $(this).attr('action'),
            method: 'POST',
            data: $(this).serialize(),
            dataType: 'json',
            success: function(data) {
                if (data.success) {
                    alert(data.message);
                    $('#qualityControlModal').modal('hide');
                    location.reload();  // Reload the page to reflect changes
                } else {
                    alert('Error: ' + JSON.stringify(data.errors));
                }
            },
            error: function() {
                alert('An error occurred while submitting the form. Please try again.');
            }
        });
    });
}
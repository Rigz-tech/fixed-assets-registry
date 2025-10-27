// Initialize all form controls
document.addEventListener('DOMContentLoaded', function() {
    // Password toggles
    document.querySelectorAll('.password-toggle').forEach(button => {
        button.addEventListener('click', function() {
            const input = this.parentElement.querySelector('input');
            const icon = this.querySelector('i');
            if (input.type === 'password') {
                input.type = 'text';
                icon.classList.replace('fa-eye', 'fa-eye-slash');
            } else {
                input.type = 'password';
                icon.classList.replace('fa-eye-slash', 'fa-eye');
            }
        });
    });

    // File upload displays
    document.querySelectorAll('.file-upload-input').forEach(input => {
        input.addEventListener('change', function() {
            const fileName = this.files[0] ? this.files[0].name : 'No file chosen';
            const display = this.closest('.file-upload-wrapper').querySelector('.file-name-display');
            if (display) display.textContent = fileName;
        });
    });

    // HTMX after swap reinitialization
    document.body.addEventListener('htmx:afterSwap', function(evt) {
        if (evt.detail.target.id.includes('FormContainer')) {
            // Reinitialize password toggles
            document.querySelectorAll('.password-toggle').forEach(button => {
                button.addEventListener('click', function() {
                    const input = this.parentElement.querySelector('input');
                    const icon = this.querySelector('i');
                    if (input.type === 'password') {
                        input.type = 'text';
                        icon.classList.replace('fa-eye', 'fa-eye-slash');
                    } else {
                        input.type = 'password';
                        icon.classList.replace('fa-eye-slash', 'fa-eye');
                    }
                });
            });

            // Reinitialize file upload displays
            document.querySelectorAll('.file-upload-input').forEach(input => {
                input.addEventListener('change', function() {
                    const fileName = this.files[0] ? this.files[0].name : 'No file chosen';
                    const display = this.closest('.file-upload-wrapper').querySelector('.file-name-display');
                    if (display) display.textContent = fileName;
                });
            });
        }
    });
});
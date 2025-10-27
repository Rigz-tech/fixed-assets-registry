/**
 * =============================================
 * THEME MANAGEMENT SYSTEM
 * =============================================
 */

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== "") {
        const cookies = document.cookie.split(";");
        for (let cookie of cookies) {
            cookie = cookie.trim();
            if (cookie.substring(0, name.length + 1) === (name + "=")) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

const csrftoken = getCookie("csrftoken");


/**
 * Sets the active theme and saves it to localStorage
 * @param {string} themeName - Name of the theme to activate
 */
function setTheme(themeName) {
    // Update the HTML data-theme attribute
    document.documentElement.setAttribute("data-theme", themeName);
    
    // Persist theme preference
    localStorage.setItem("theme", themeName);
    
    // Highlight the active theme button
    highlightActiveButton(themeName);

    // Optional: Update body class for additional styling hooks
    document.body.className = themeName + "-theme";
}

/**
 * Highlights the active theme button in the UI
 * @param {string} themeName - Name of the currently active theme
 */
function highlightActiveButton(themeName) {
    document.querySelectorAll(".theme-btn").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.theme === themeName);
    });
}

/**
 * Initializes the theme based on user preference or system settings
 */
function initializeTheme() {
    const savedTheme = localStorage.getItem("theme");
    const systemPrefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;

    // Theme selection priority: Saved theme > System preference > Default ('natural')
    const initialTheme = savedTheme || (systemPrefersDark ? "dark" : "light") || "natural";
    setTheme(initialTheme);
}

// Initialize theme on page load
initializeTheme();

/**
 * Listens for system theme changes (only applies when no manual preference is set)
 */
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
    if (!localStorage.getItem("theme")) {
        setTheme(e.matches ? "dark" : "light");
    }
});

/**
 * =============================================
 * HONEYCOMB INTERACTIVITY
 * =============================================
 */

// Add subtle rotation and hover effects to honeycomb cells
document.querySelectorAll(".hexagon-menu-item").forEach((cell) => {
    // Apply random slight rotation (-3deg to 3deg)
    const rotation = Math.random() * 6 - 3;
    cell.style.transform = `rotate(${rotation}deg)`;

    // Hover effects for desktop
    cell.addEventListener("mouseenter", () => {
        cell.style.transform = `rotate(${rotation}deg) scale(1.1) translateY(-10px)`;
    });

    cell.addEventListener("mouseleave", () => {
        cell.style.transform = `rotate(${rotation}deg)`;
    });

    // Touch effects for mobile
    cell.addEventListener("touchstart", () => {
        cell.style.transform = `rotate(${rotation}deg) scale(1.1) translateY(-10px)`;
    });

    cell.addEventListener("touchend", () => {
        cell.style.transform = `rotate(${rotation}deg)`;
    });
});

/**
 * =============================================
 * VIEWPORT & LAYOUT MANAGEMENT
 * =============================================
 */

/**
 * Prevents unwanted zooming on mobile devices
 */
document.addEventListener("touchmove", function (e) {
    if (e.scale !== 1) {
        e.preventDefault();
    }
}, { passive: false });

/**
 * Sets custom viewport height variable for mobile browsers
 */
function setViewportHeight() {
    let vh = window.innerHeight * 0.01;
    document.documentElement.style.setProperty("--vh", `${vh}px`);
}

// Initialize and update on resize
setViewportHeight();
window.addEventListener("resize", setViewportHeight);

/**
 * Equalizes modal heights for consistent layout
 */
function equalizeModalHeights() {
    const modals = document.querySelectorAll(".modal");
    if (!modals.length) return;

    const isSmallDevice = window.innerWidth < 768;

    // Reset styles first
    modals.forEach((modal) => {
        modal.style.minHeight = "";
        modal.style.margin = "";
    });

    if (!isSmallDevice) {
        // Large screens: Equal heights based on tallest modal
        const maxHeight = Math.max(
            ...Array.from(modals).map((modal) => modal.scrollHeight)
        );

        modals.forEach((modal) => {
            modal.style.minHeight = `${maxHeight}px`;
        });
    } else {
        // Small screens: Fit content with margin
        modals.forEach((modal) => {
            modal.style.minHeight = "fit-content";
            modal.style.margin = "10px 0";
        });
    }
}

/**
 * Debounce function to limit how often a function is called
 * @param {Function} func - Function to debounce
 * @param {number} delay - Delay in milliseconds
 * @returns {Function} Debounced function
 */
const debounce = (func, delay) => {
    let timeout;
    return () => {
        clearTimeout(timeout);
        timeout = setTimeout(func, delay);
    };
};

// Initialize and update on resize
window.addEventListener("DOMContentLoaded", equalizeModalHeights);
window.addEventListener("resize", debounce(equalizeModalHeights, 100));

/**
 * =============================================
 * FORM HANDLING & VALIDATION
 * =============================================
 */

/**
 * Handles HTMX form submission responses
 */
document.body.addEventListener("htmx:afterSwap", function (event) {
    if (event.detail.target.id === "message") {
        const response = JSON.parse(event.detail.xhr.response);
        const messageDiv = document.getElementById("message");

        if (response.success) {
            // Success case
            messageDiv.innerHTML = `<div class="alert alert-success" style="font-size: larger; font-weight: bold;">${response.message}</div>`;
            document.querySelector("form").reset();

            // Optionally close the accordion after successful submission
            const collapseElement = document.querySelector(".collapse.show");
            if (collapseElement) {
                bootstrap.Collapse.getInstance(collapseElement).hide();
            }
        } else if (response.errors) {
            // Error case with validation errors
            const errorMessages = Object.values(response.errors).flat().join("<br>");
            messageDiv.innerHTML = `<div class="alert alert-danger" style="font-size: larger; font-weight: bold;">${errorMessages}</div>`;
        } else {
            // General error case
            messageDiv.innerHTML = `<div class="alert alert-danger" style="font-size: larger; font-weight: bold;">${response.message}</div>`;
        }
    }
});

/**
 * Initializes jQuery tooltips and form handling
 */
$(document).ready(function () {
    // Initialize Bootstrap tooltips
    $('[data-toggle="tooltip"]').tooltip();

    // Handle AJAX form submissions
    $("form").on("submit", function (e) {
        e.preventDefault();
        const form = $(this);

        $.ajax({
            url: form.attr("action") || window.location.href,
            type: "POST",
            data: form.serialize(),
            dataType: "json",
            headers: {
                "X-CSRFToken": csrftoken
            },
            success: function (response) {
                // Clear previous messages and errors
                $("#message").empty();
                $(".invalid-feedback").remove();
                $(".is-invalid").removeClass("is-invalid");

                if (response.success) {
                    // Display success message
                    $("#message").html(
                        '<div class="alert alert-success">' + response.message + "</div>"
                    );
                    // Reset the form
                    form[0].reset();
                } else {
                    // Display error messages
                    if (response.errors) {
                        $.each(response.errors, function (field, errors) {
                            const inputField = $("#id_" + field);
                            inputField.addClass("is-invalid");
                            inputField.after(
                                '<div class="invalid-feedback">' + errors.join(", ") + "</div>"
                            );
                        });
                    } else if (response.message) {
                        $("#message").html(
                            '<div class="alert alert-danger">' + response.message + "</div>"
                        );
                    }
                }
            },
            error: function (xhr, status, error) {
                $("#message").html(
                    '<div class="alert alert-danger">An error occurred. Please try again.</div>'
                );
            },
        });
    });
});

/**
 * Toggles password visibility
 * @param {HTMLElement} button - The toggle button element
 */
function togglePasswordVisibility(button) {
    const input = button.parentElement.querySelector("input");
    const icon = button.querySelector("i");

    if (input.type === "password") {
        input.type = "text";
        icon.classList.replace("fa-eye", "fa-eye-slash");
    } else {
        input.type = "password";
        icon.classList.replace("fa-eye-slash", "fa-eye");
    }
}

/**
 * Shows a specific form and hides others
 * @param {string} formType - ID of the form to show
 */
function showForm(formType) {
    document.querySelectorAll(".form-container").forEach((form) => {
        form.style.display = "none";
    });
    
    const targetForm = document.getElementById(`${formType}-form`);
    if (targetForm) {
        targetForm.style.display = "block";
        // Smooth scroll to form
        targetForm.scrollIntoView({ behavior: "smooth", block: "start" });
    }
}

/**
 * Previews an image before upload
 * @param {Event} event - The file input change event
 * @param {string} previewId - The ID of the image preview element
 */
function previewImage(event, previewId) {
    const input = event.target;
    const preview = document.getElementById(previewId);

    if (input.files && input.files[0]) {
        const reader = new FileReader();
        reader.onload = function (e) {
            preview.src = e.target.result;
            preview.style.display = "block";
        };
        reader.readAsDataURL(input.files[0]);
    }
}

/**
 * =============================================
 * DOM READY HANDLERS
 * =============================================
 */

document.addEventListener("DOMContentLoaded", function () {
    // Auto-close alerts after 5 seconds
    const alerts = document.querySelectorAll(".alert");
    alerts.forEach((alert) => {
        setTimeout(() => {
            alert.classList.remove("show");
            setTimeout(() => alert.remove(), 150);
        }, 5000);
    });

    // Toggle between forms
    document.querySelectorAll(".toggle-form").forEach((button) => {
        button.addEventListener("click", function (e) {
            e.preventDefault();
            const targetId = this.getAttribute("data-target");
            document.querySelectorAll(".glass-form-container").forEach((form) => {
                form.classList.add("hidden");
            });
            document.getElementById(targetId).classList.remove("hidden");
        });
    });

    // Password toggle functionality
    document.querySelectorAll(".password-toggle").forEach((button) => {
        button.addEventListener("click", function () {
            const input = this.parentElement.querySelector("input");
            const icon = this.querySelector("i");
            if (input.type === "password") {
                input.type = "text";
                icon.classList.replace("fa-eye", "fa-eye-slash");
            } else {
                input.type = "password";
                icon.classList.replace("fa-eye-slash", "fa-eye");
            }
        });
    });

    // Password strength indicator
    document.querySelectorAll("#reg-password").forEach((input) => {
        input.addEventListener("input", function () {
            const strengthBar = this.closest(".form-group").querySelector(".strength-bar");
            const strengthText = this.closest(".form-group").querySelector(".strength-text");
            const length = this.value.length;

            let width = "0%";
            let color = "#ff4757";
            let text = "Weak";

            if (length > 0) width = "25%";
            if (length >= 6) {
                width = "50%";
                color = "#ffa502";
                text = "Fair";
            }
            if (length >= 8 && /[A-Z]/.test(this.value) && /[0-9]/.test(this.value)) {
                width = "75%";
                color = "#2ed573";
                text = "Good";
            }
            if (length >= 10 &&
                /[A-Z]/.test(this.value) &&
                /[0-9]/.test(this.value) &&
                /[^A-Za-z0-9]/.test(this.value)
            ) {
                width = "100%";
                color = "#1dd1a1";
                text = "Strong";
            }

            strengthBar.style.background = `linear-gradient(to right, ${color} ${width}, #ddd ${width})`;
            strengthText.textContent = text;
            strengthText.style.color = color;
        });
    });

    // Major region form submission handler
    document.querySelectorAll("form").forEach((form) => {
        form.addEventListener("submit", function (e) {
            if (this.querySelector('[name="form_type"]')?.value === "major_region") {
                e.preventDefault();
                const formData = new FormData(this);

                fetch(window.location.href, {
                    method: "POST",
                    body: formData,
                    headers: {
                        "X-Requested-With": "XMLHttpRequest",
                        "X-CSRFToken": csrftoken,
                    },
                })
                    .then((response) => response.json())
                    .then((data) => {
                        if (data.success) {
                            alert(data.message);
                            // Optionally reset form or update UI
                            this.reset();
                            document.getElementById("region-code-preview").value = "Auto-generated";
                        } else {
                            // Display errors
                            const errorDiv = this.querySelector(".form-error");
                            if (errorDiv) {
                                errorDiv.innerHTML = "";
                                if (data.errors && data.errors.major_region) {
                                    data.errors.major_region.forEach((error) => {
                                        errorDiv.innerHTML += `<div>${error}</div>`;
                                    });
                                }
                            }
                        }
                    })
                    .catch((error) => console.error("Error:", error));
            }
        });
    });
});

document.addEventListener('DOMContentLoaded', function() {
    // Make sure popup links work properly
    document.querySelectorAll('.popup-links a').forEach(link => {
        link.style.pointerEvents = 'auto';
    });
    
    // Make the entire icon-container clickable for the tab
    document.querySelectorAll('.icon-container').forEach(container => {
        container.addEventListener('click', function(e) {
            if (!e.target.closest('.popup-links')) {
                const tab = this.querySelector('[data-bs-toggle="tab"]');
                if (tab) {
                    const tabInstance = new bootstrap.Tab(tab);
                    tabInstance.show();
                }
            }
        });
    });
});

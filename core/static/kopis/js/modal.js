// modal.js

const studentCards = document.querySelectorAll('.student-card');
const modal = document.getElementById('student-modal');
const modalContent = document.querySelector('.modal-content');

studentCards.forEach(card => {
    card.addEventListener('click', () => {
        const studentId = card.getAttribute('data-student-id');
        fetch(`/get_student/${studentId}/`)  // Create a new view to retrieve student details
            .then(response => response.json())
            .then(data => {
                // Populate modal content with student details
                modalContent.innerHTML = `
                    <h2>Student Details</h2>
                    <p>ID: ${data.id}</p>
                    <p>Name: ${data.name}</p>
                    <img src="${data.image_url}" alt="${data.name}">
                `;
                modal.style.display = 'block';
            });
    });
});

// Close the modal when clicking outside of it
window.addEventListener('click', (event) => {
    if (event.target === modal) {
        modal.style.display = 'none';
    }
});


// modal.js
// ...

studentCards.forEach(card => {
    card.addEventListener('click', () => {
        // ...
        modal.style.display = 'block';
        modal.classList.add('active');  // Add 'active' class to darken the background
    });
});

// Close the modal when clicking outside of it
window.addEventListener('click', (event) => {
    if (event.target === modal) {
        modal.style.display = 'none';
        modal.classList.remove('active');  // Remove 'active' class
    }
});

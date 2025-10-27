// Create a separate charts.js file
const chartConfigs = {
    prescriptionChart: {
        type: 'line',
        options: {
            responsive: true,
            scales: { y: { beginAtZero: true } }
        }
    },
    // ... other chart configs
    revenueChart: {
        type: 'line',
        options: {
            responsive: true,
            scales: { y: { beginAtZero: true } }
        }
    },
    inventoryChart: {
        type: 'bar',
        options: {
            responsive: true,
            scales: { y: { beginAtZero: true } }
        }
    }
};

function initializeCharts() {
    Object.entries(chartConfigs).forEach(([id, config]) => {
        const ctx = document.getElementById(id);
        if (ctx) {
            new Chart(ctx.getContext('2d'), {
                ...config,
                data: getChartData(id)
            });
        }
    });
}

function getChartData(chartId) {
    switch(chartId) {
        case 'prescriptionChart':
            return {
                labels: JSON.parse('{{ prescription_labels|escapejs }}'),
                datasets: [{
                    label: 'Daily Prescriptions',
                    data: JSON.parse('{{ prescription_data|escapejs }}'),
                    backgroundColor: 'rgba(54, 162, 235, 0.2)',
                    borderColor: 'rgba(54, 162, 235, 1)',
                    borderWidth: 1,
                    tension: 0.1
                }]
            };
        case 'revenueChart':
            return {
                labels: JSON.parse('{{ revenue_labels|escapejs }}'),
                datasets: [{
                    label: 'Daily Revenue',
                    data: JSON.parse('{{ revenue_data|escapejs }}'),
                    backgroundColor: 'rgba(75, 192, 192, 0.2)',
                    borderColor: 'rgba(75, 192, 192, 1)',
                    borderWidth: 1
                }]
            };
        case 'inventoryChart':
            return {
                labels: JSON.parse('{{ inventory_labels|escapejs }}'),
                datasets: [{
                    label: 'Inventory Levels',
                    data: JSON.parse('{{ inventory_data|escapejs }}'),
                    backgroundColor: 'rgba(255, 99, 132, 0.2)',
                    borderColor: 'rgba(255, 99, 132, 1)',
                    borderWidth: 1
                }]
            };
        // ... other cases
        default:
            return null;
    }
}
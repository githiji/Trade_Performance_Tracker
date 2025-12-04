const ctx = document.getElementById('strategyChart').getContext('2d');
  const data = JSON.parse('{{ chart_data|safe }}');

  new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: data.labels,
      datasets: [{
        label: 'Strategy Performance',
        data: data.data,
        backgroundColor: ['#22c55e', '#ef4444'],
        borderWidth: 1
      }]
    },
    options: {
      plugins: {
        legend: {
          position: 'bottom',
          labels: {
            font: { size: 14 }
          }
        }
      }
    }
  });
document.addEventListener("DOMContentLoaded", function () {
  const canvas = document.getElementById("strategyChart");
  if (!canvas) return;

  const rawData = document.getElementById("strategy-chart-data");
  if (!rawData) {
    console.error("Chart data not found");
    return;
  }

  const chartData = JSON.parse(rawData.textContent);
  const ctx = canvas.getContext("2d");

  new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: chartData.labels,
      datasets: [{
        data: chartData.data,
        backgroundColor: ["#22c55e", "#ef4444"],
        borderWidth: 1
      }]
    },
    options: {
      responsive: true,
      plugins: {
        legend: {
          position: "bottom"
        }
      }
    }
  });
});

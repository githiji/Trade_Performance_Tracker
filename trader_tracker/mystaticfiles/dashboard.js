document.addEventListener("DOMContentLoaded", () => {
    const labels = JSON.parse(document.getElementById("labels-data").textContent);
    const equity = JSON.parse(document.getElementById("equity-data").textContent);

    // ---------------- EQUITY CURVE ----------------
    const ctx = document.getElementById("equityChart").getContext("2d");
    new Chart(ctx, {
        type: "line",
        data: {
            labels: labels,
            datasets: [{
                label: "Equity Curve",
                data: equity,
                fill: false,
                borderColor: "rgb(75, 192, 192)",
                tension: 0.3
            }]
        }
    });

    // ---------------- STRATEGY GAUGE ----------------
    const strategyRatio = window.strategyRatio;  
    let gaugeColor = "#ef4444"; 

    if (strategyRatio >= 80) gaugeColor = "#22c55e";
    else if (strategyRatio >= 50) gaugeColor = "#facc15";

    const ctxGauge = document.getElementById("strategyGauge").getContext("2d");

    new Chart(ctxGauge, {
        type: "doughnut",
        data: {
            labels: ["Win %", "Remaining"],
            datasets: [{
                data: [strategyRatio, 100 - strategyRatio],
                backgroundColor: [gaugeColor, "#e5e7eb"],
                borderWidth: 0,
                cutout: "80%"
            }]
        },
        options: {
            responsive: true,
            rotation: -90,
            circumference: 180,
            plugins: {
                legend: { display: false },
                tooltip: { enabled: false }
            }
        }
    });
});
// this is not loading in my page , it displays no charts at all.
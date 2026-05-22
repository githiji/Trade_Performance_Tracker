document.addEventListener("DOMContentLoaded", () => {
    if (typeof Chart === "undefined") {
        return;
    }

    const clampPercent = (value) => {
        const number = Number(value);

        if (!Number.isFinite(number)) {
            return 0;
        }

        return Math.min(Math.max(number, 0), 100);
    };

    const formatPercent = (value) => {
        return new Intl.NumberFormat("en-US", {
            maximumFractionDigits: 2
        }).format(value);
    };

    const labelsData = document.getElementById("labels-data");
    const equityData = document.getElementById("equity-data");
    const equityChart = document.getElementById("equityChart");

    if (labelsData && equityData && equityChart) {
        const labels = JSON.parse(labelsData.textContent);
        const equity = JSON.parse(equityData.textContent);

        new Chart(equityChart.getContext("2d"), {
            type: "line",
            data: {
                labels,
                datasets: [{
                    label: "Equity Curve",
                    data: equity,
                    fill: false,
                    borderColor: "#2563eb",
                    backgroundColor: "rgba(37, 99, 235, 0.12)",
                    tension: 0.3
                }]
            },
            options: {
                responsive: true,
                plugins: {
                    legend: { display: false }
                },
                scales: {
                    y: {
                        ticks: {
                            callback: (value) => `$${value}`
                        }
                    }
                }
            }
        });
    }

    const gaugeCanvas = document.getElementById("strategyGauge");

    if (!gaugeCanvas) {
        return;
    }

    const disciplineScore = clampPercent(
        gaugeCanvas.dataset.score || window.consistencyScore
    );
    const gaugeValue = document.getElementById("strategyGaugeValue");
    const gaugeLabel = document.getElementById("strategyGaugeLabel");
    let gaugeColor = "#ef4444";
    let label = "Needs Work";

    if (disciplineScore >= 80) {
        gaugeColor = "#16a34a";
        label = "Strong";
    } else if (disciplineScore >= 50) {
        gaugeColor = "#eab308";
        label = "Building";
    }

    if (gaugeValue) {
        gaugeValue.textContent = `${formatPercent(disciplineScore)}%`;
        gaugeValue.style.color = gaugeColor;
    }

    if (gaugeLabel) {
        gaugeLabel.textContent = label;
    }

    new Chart(gaugeCanvas.getContext("2d"), {
        type: "doughnut",
        data: {
            labels: ["Discipline", "Remaining"],
            datasets: [{
                data: [disciplineScore, 100 - disciplineScore],
                backgroundColor: [gaugeColor, "#e5e7eb"],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            rotation: -90,
            circumference: 180,
            cutout: "78%",
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (context) => `${context.label}: ${context.parsed}%`
                    }
                }
            }
        }
    });
});

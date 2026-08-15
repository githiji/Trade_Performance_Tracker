document.addEventListener("DOMContentLoaded", () => {
    if (typeof Chart === "undefined") {
        return;
    }

    const isDarkMode = () => document.documentElement.classList.contains("dark");

    const getThemeColors = () => {
        const dark = isDarkMode();
        return {
            textColor: dark ? "#94a3b8" : "#64748b",
            gridColor: dark ? "rgba(255, 255, 255, 0.06)" : "rgba(0, 0, 0, 0.05)",
            zeroLineColor: dark ? "rgba(255, 255, 255, 0.2)" : "rgba(0, 0, 0, 0.18)",
            tooltipBg: dark ? "#0f172a" : "#1e293b",
            tooltipText: "#ffffff",
        };
    };

    const formatCurrency = (val) => {
        const num = Number(val);
        if (!Number.isFinite(num)) return "$0.00";
        return (num < 0 ? "-$" : "$") + Math.abs(num).toLocaleString("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
    };

    let equityChartInstance = null;
    let dailyPnlChartInstance = null;

    const renderCharts = () => {
        const theme = getThemeColors();

        // 1. Equity Curve Chart
        const labelsElem = document.getElementById("labels-data");
        const equityElem = document.getElementById("equity-data");
        const equityCanvas = document.getElementById("equityChart");

        if (labelsElem && equityElem && equityCanvas) {
            try {
                const labels = JSON.parse(labelsElem.textContent || "[]");
                const equity = JSON.parse(equityElem.textContent || "[]");

                if (equityChartInstance) {
                    equityChartInstance.destroy();
                }

                const ctx = equityCanvas.getContext("2d");
                const gradient = ctx.createLinearGradient(0, 0, 0, equityCanvas.height || 260);
                const isPositiveTrend = equity.length >= 2 ? (equity[equity.length - 1] >= equity[0]) : true;
                const lineColor = isPositiveTrend ? "#10b981" : "#3b82f6";

                if (isPositiveTrend) {
                    gradient.addColorStop(0, "rgba(16, 185, 129, 0.28)");
                    gradient.addColorStop(1, "rgba(16, 185, 129, 0.00)");
                } else {
                    gradient.addColorStop(0, "rgba(59, 130, 246, 0.28)");
                    gradient.addColorStop(1, "rgba(59, 130, 246, 0.00)");
                }

                equityChartInstance = new Chart(ctx, {
                    type: "line",
                    data: {
                        labels: labels.length ? labels : ["Start"],
                        datasets: [{
                            label: "Equity",
                            data: equity.length ? equity : [0],
                            fill: true,
                            backgroundColor: gradient,
                            borderColor: lineColor,
                            borderWidth: 2.2,
                            tension: 0.25,
                            pointRadius: equity.length > 40 ? 0 : 3,
                            pointHoverRadius: 5,
                            pointBackgroundColor: lineColor,
                            pointBorderColor: "#ffffff",
                            pointBorderWidth: 1.5,
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: {
                            intersect: false,
                            mode: "index"
                        },
                        plugins: {
                            legend: { display: false },
                            tooltip: {
                                backgroundColor: theme.tooltipBg,
                                titleColor: theme.tooltipText,
                                bodyColor: theme.tooltipText,
                                borderColor: theme.gridColor,
                                borderWidth: 1,
                                padding: 10,
                                cornerRadius: 8,
                                displayColors: false,
                                callbacks: {
                                    title: (items) => items[0] ? `Date: ${items[0].label}` : "",
                                    label: (item) => `Balance: ${formatCurrency(item.raw)}`
                                }
                            }
                        },
                        scales: {
                            x: {
                                grid: {
                                    color: theme.gridColor,
                                    drawBorder: false
                                },
                                ticks: {
                                    color: theme.textColor,
                                    font: { size: 11 },
                                    maxRotation: 0,
                                    autoSkip: true,
                                    maxTicksLimit: 8
                                }
                            },
                            y: {
                                grid: {
                                    color: theme.gridColor,
                                    drawBorder: false
                                },
                                ticks: {
                                    color: theme.textColor,
                                    font: { size: 11 },
                                    callback: (val) => formatCurrency(val)
                                }
                            }
                        }
                    }
                });
            } catch (e) {
                console.error("Error initializing equity chart:", e);
            }
        }

        // 2. Daily P&L Bar Chart
        const dailyDatesElem = document.getElementById("daily-chart-dates-data");
        const dailyPnlElem = document.getElementById("daily-chart-pnl-data");
        const dailyPnlCanvas = document.getElementById("dailyPnlChart");

        if (dailyDatesElem && dailyPnlElem && dailyPnlCanvas) {
            try {
                const dates = JSON.parse(dailyDatesElem.textContent || "[]");
                const pnlValues = JSON.parse(dailyPnlElem.textContent || "[]");

                if (dailyPnlChartInstance) {
                    dailyPnlChartInstance.destroy();
                }

                const barBackgrounds = pnlValues.map(v => v >= 0 ? "rgba(16, 185, 129, 0.85)" : "rgba(244, 63, 94, 0.85)");
                const barBorders = pnlValues.map(v => v >= 0 ? "#10b981" : "#f43f5e");

                dailyPnlChartInstance = new Chart(dailyPnlCanvas.getContext("2d"), {
                    type: "bar",
                    data: {
                        labels: dates,
                        datasets: [{
                            label: "Daily P&L",
                            data: pnlValues,
                            backgroundColor: barBackgrounds,
                            borderColor: barBorders,
                            borderWidth: 1,
                            borderRadius: 4,
                            borderSkipped: false,
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: {
                            intersect: false,
                            mode: "index"
                        },
                        plugins: {
                            legend: { display: false },
                            tooltip: {
                                backgroundColor: theme.tooltipBg,
                                titleColor: theme.tooltipText,
                                bodyColor: theme.tooltipText,
                                borderColor: theme.gridColor,
                                borderWidth: 1,
                                padding: 10,
                                cornerRadius: 8,
                                displayColors: false,
                                callbacks: {
                                    title: (items) => items[0] ? `Trading Day: ${items[0].label}` : "",
                                    label: (item) => {
                                        const p = item.raw;
                                        const sign = p > 0 ? "+" : "";
                                        return `Daily P&L: ${sign}${formatCurrency(p)}`;
                                    }
                                }
                            }
                        },
                        scales: {
                            x: {
                                grid: {
                                    display: false,
                                    drawBorder: false
                                },
                                ticks: {
                                    color: theme.textColor,
                                    font: { size: 11 },
                                    maxRotation: 0,
                                    autoSkip: true,
                                    maxTicksLimit: 10
                                }
                            },
                            y: {
                                grid: {
                                    color: (context) => context.tick.value === 0 ? theme.zeroLineColor : theme.gridColor,
                                    lineWidth: (context) => context.tick.value === 0 ? 1.8 : 1,
                                    drawBorder: false
                                },
                                ticks: {
                                    color: theme.textColor,
                                    font: { size: 11 },
                                    callback: (val) => {
                                        const sign = val > 0 ? "+" : "";
                                        return sign + formatCurrency(val);
                                    }
                                }
                            }
                        }
                    }
                });
            } catch (e) {
                console.error("Error initializing daily P&L chart:", e);
            }
        }
    };

    renderCharts();

    // Re-render charts on theme change
    document.addEventListener("click", (e) => {
        if (e.target && (e.target.id === "theme-toggle" || e.target.closest("#theme-toggle"))) {
            setTimeout(renderCharts, 50);
        }
    });

    // Observer for dark class mutation
    const observer = new MutationObserver(() => {
        renderCharts();
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
});

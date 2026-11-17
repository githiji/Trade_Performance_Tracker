/**
 * Strategy Analytics & Charts
 * Handles Win/Loss Doughnut Chart, Strategy Comparison Bar Chart,
 * dynamic theme switching, empty states, and interactive filtering.
 */

document.addEventListener("DOMContentLoaded", () => {
    if (typeof Chart === "undefined") {
        console.warn("Chart.js is not loaded.");
        return;
    }

    const isDarkMode = () => document.documentElement.classList.contains("dark");

    const getThemeColors = () => {
        const dark = isDarkMode();
        return {
            dark,
            textColor: dark ? "#94a3b8" : "#64748b",
            textPrimary: dark ? "#f8fafc" : "#0f172a",
            textMuted: dark ? "#64748b" : "#94a3b8",
            gridColor: dark ? "rgba(255, 255, 255, 0.06)" : "rgba(0, 0, 0, 0.05)",
            zeroLineColor: dark ? "rgba(255, 255, 255, 0.2)" : "rgba(0, 0, 0, 0.18)",
            tooltipBg: dark ? "#0f172a" : "#1e293b",
            tooltipBorder: dark ? "#334155" : "#cbd5e1",
            chartBorderColor: dark ? "#0f172a" : "#ffffff",
            placeholderRing: dark ? "rgba(51, 65, 85, 0.5)" : "rgba(226, 232, 240, 0.9)",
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

    const parseChartData = () => {
        let raw = null;

        // 1. Try script tag with id="strategy-chart-data"
        const scriptEl = document.getElementById("strategy-chart-data");
        if (scriptEl && scriptEl.textContent) {
            try {
                raw = JSON.parse(scriptEl.textContent);
                if (typeof raw === "string") {
                    raw = JSON.parse(raw);
                }
            } catch (e) {
                console.warn("Failed to parse strategy-chart-data JSON:", e);
            }
        }

        // 2. Fallback to canvas dataset or attribute
        if (!raw) {
            const canvas = document.getElementById("strategyChart");
            if (canvas) {
                const attr = canvas.dataset.chart || canvas.getAttribute("data-chart");
                if (attr) {
                    try {
                        raw = JSON.parse(attr);
                    } catch (e) {
                        console.warn("Failed to parse canvas data-chart:", e);
                    }
                }
            }
        }

        return raw || { labels: ["Wins", "Losses"], data: [0, 0] };
    };

    let doughnutChartInstance = null;
    let comparisonChartInstance = null;
    let currentComparisonMode = "pnl"; // "pnl", "win_rates", "trades"

    // Center text plugin for doughnut chart
    const centerTextPlugin = {
        id: "strategyCenterText",
        beforeDraw: (chart) => {
            const { width, height, ctx } = chart;
            const theme = getThemeColors();
            ctx.save();
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";

            const centerX = width / 2;
            const centerY = height / 2;

            if (chart._isEmptyState) {
                ctx.font = "600 13px system-ui, -apple-system, sans-serif";
                ctx.fillStyle = theme.textMuted;
                ctx.fillText("No Trades", centerX, centerY - 8);
                ctx.font = "400 11px system-ui, -apple-system, sans-serif";
                ctx.fillText("Recorded Yet", centerX, centerY + 10);
            } else {
                const wr = chart._winRate !== undefined ? `${chart._winRate}%` : "—";
                ctx.font = "bold 24px system-ui, -apple-system, sans-serif";
                ctx.fillStyle = theme.textPrimary;
                ctx.fillText(wr, centerX, centerY - 6);
                ctx.font = "600 10px system-ui, -apple-system, sans-serif";
                ctx.fillStyle = theme.textMuted;
                ctx.fillText("WIN RATE", centerX, centerY + 16);
            }
            ctx.restore();
        }
    };

    // 1. Render Doughnut Chart (Win / Loss)
    const renderDoughnutChart = (chartData) => {
        const canvas = document.getElementById("strategyChart");
        if (!canvas) return;

        if (doughnutChartInstance) {
            doughnutChartInstance.destroy();
            doughnutChartInstance = null;
        }

        const theme = getThemeColors();
        const wins = (chartData.data && chartData.data[0]) || 0;
        const losses = (chartData.data && chartData.data[1]) || 0;
        const total = wins + losses;
        const isEmpty = total === 0;

        const ctx = canvas.getContext("2d");

        const dataConfig = isEmpty ? {
            labels: ["No Trades"],
            datasets: [{
                data: [1],
                backgroundColor: [theme.placeholderRing],
                borderWidth: 0,
                hoverOffset: 0,
            }]
        } : {
            labels: ["Wins", "Losses"],
            datasets: [{
                data: [wins, losses],
                backgroundColor: ["#10b981", "#f43f5e"],
                borderColor: theme.chartBorderColor,
                borderWidth: 3,
                hoverOffset: 6,
            }]
        };

        const winRate = chartData.win_rate !== undefined ? chartData.win_rate : (total > 0 ? ((wins / total) * 100).toFixed(1) : 0);

        doughnutChartInstance = new Chart(ctx, {
            type: "doughnut",
            data: dataConfig,
            plugins: [centerTextPlugin],
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "72%",
                animation: {
                    animateScale: true,
                    animateRotate: true,
                    duration: 750,
                },
                plugins: {
                    legend: {
                        display: !isEmpty,
                        position: "bottom",
                        labels: {
                            color: theme.textColor,
                            font: { size: 12, weight: "600" },
                            padding: 16,
                            usePointStyle: true,
                            pointStyle: "circle",
                            generateLabels: (chart) => {
                                const ds = chart.data.datasets[0];
                                return chart.data.labels.map((label, idx) => {
                                    const val = ds.data[idx] || 0;
                                    const pct = total > 0 ? ((val / total) * 100).toFixed(1) : 0;
                                    return {
                                        text: `${label}: ${val} (${pct}%)`,
                                        fillStyle: ds.backgroundColor[idx],
                                        strokeStyle: ds.backgroundColor[idx],
                                        lineWidth: 0,
                                        hidden: false,
                                        index: idx
                                    };
                                });
                            }
                        }
                    },
                    tooltip: {
                        enabled: !isEmpty,
                        backgroundColor: theme.tooltipBg,
                        titleColor: "#ffffff",
                        bodyColor: "#ffffff",
                        borderColor: theme.tooltipBorder,
                        borderWidth: 1,
                        padding: 10,
                        cornerRadius: 8,
                        callbacks: {
                            label: (ctx) => {
                                const val = ctx.raw || 0;
                                const pct = total > 0 ? ((val / total) * 100).toFixed(1) : 0;
                                return ` ${ctx.label}: ${val} trades (${pct}%)`;
                            }
                        }
                    }
                }
            }
        });

        doughnutChartInstance._isEmptyState = isEmpty;
        doughnutChartInstance._winRate = winRate;
    };

    // 2. Render Strategy Comparison Bar Chart
    const renderComparisonChart = (chartData) => {
        const canvas = document.getElementById("strategyComparisonChart");
        if (!canvas) return;

        if (comparisonChartInstance) {
            comparisonChartInstance.destroy();
            comparisonChartInstance = null;
        }

        const theme = getThemeColors();
        const strat = chartData.strategies || { names: [], pnl: [], win_rates: [], trades: [] };
        const names = strat.names || [];

        const emptyContainer = document.getElementById("comparisonEmptyState");
        const chartWrapper = document.getElementById("comparisonChartWrapper");

        if (names.length === 0) {
            if (emptyContainer) emptyContainer.classList.remove("hidden");
            if (chartWrapper) chartWrapper.classList.add("hidden");
            return;
        }

        if (emptyContainer) emptyContainer.classList.add("hidden");
        if (chartWrapper) chartWrapper.classList.remove("hidden");

        const ctx = canvas.getContext("2d");

        let datasetLabel = "Net P&L ($)";
        let datasetData = [];
        let datasetColors = [];

        if (currentComparisonMode === "pnl") {
            datasetLabel = "Net P&L ($)";
            datasetData = strat.pnl || [];
            datasetColors = datasetData.map(val => Number(val) >= 0 ? "#10b981" : "#f43f5e");
        } else if (currentComparisonMode === "win_rates") {
            datasetLabel = "Win Rate (%)";
            datasetData = strat.win_rates || [];
            datasetColors = datasetData.map(val => Number(val) >= 50 ? "#06b6d4" : "#94a3b8");
        } else if (currentComparisonMode === "trades") {
            datasetLabel = "Total Trades";
            datasetData = strat.trades || [];
            datasetColors = names.map(() => "#6366f1");
        }

        comparisonChartInstance = new Chart(ctx, {
            type: "bar",
            data: {
                labels: names,
                datasets: [{
                    label: datasetLabel,
                    data: datasetData,
                    backgroundColor: datasetColors,
                    borderRadius: 8,
                    borderSkipped: false,
                    maxBarThickness: 44,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: { duration: 600 },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: theme.tooltipBg,
                        titleColor: "#ffffff",
                        bodyColor: "#ffffff",
                        borderColor: theme.tooltipBorder,
                        borderWidth: 1,
                        padding: 10,
                        cornerRadius: 8,
                        callbacks: {
                            label: (ctx) => {
                                const val = ctx.raw;
                                if (currentComparisonMode === "pnl") {
                                    const sign = val > 0 ? "+" : "";
                                    return ` P&L: ${sign}${formatCurrency(val)}`;
                                } else if (currentComparisonMode === "win_rates") {
                                    return ` Win Rate: ${val}%`;
                                } else {
                                    return ` Trades: ${val}`;
                                }
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { display: false, drawBorder: false },
                        ticks: {
                            color: theme.textColor,
                            font: { size: 11, weight: "600" },
                            maxRotation: 25,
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
                                if (currentComparisonMode === "pnl") {
                                    const sign = val > 0 ? "+" : "";
                                    return sign + formatCurrency(val);
                                } else if (currentComparisonMode === "win_rates") {
                                    return `${val}%`;
                                } else {
                                    return Number.isInteger(val) ? val : "";
                                }
                            }
                        }
                    }
                }
            }
        });
    };

    // Render all charts
    const renderAll = () => {
        const chartData = parseChartData();
        renderDoughnutChart(chartData);
        renderComparisonChart(chartData);
    };

    renderAll();

    // Comparison Mode Tabs
    const tabPnl = document.getElementById("tab-comp-pnl");
    const tabWr = document.getElementById("tab-comp-wr");
    const tabTrades = document.getElementById("tab-comp-trades");

    const updateTabStyles = (activeTab) => {
        [tabPnl, tabWr, tabTrades].forEach(btn => {
            if (!btn) return;
            if (btn === activeTab) {
                btn.className = "rounded-xl bg-cyan-400 px-3 py-1.5 text-xs font-bold text-slate-950 shadow-sm transition";
            } else {
                btn.className = "rounded-xl bg-slate-100 dark:bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700 transition";
            }
        });
    };

    if (tabPnl) {
        tabPnl.addEventListener("click", () => {
            currentComparisonMode = "pnl";
            updateTabStyles(tabPnl);
            renderComparisonChart(parseChartData());
        });
    }
    if (tabWr) {
        tabWr.addEventListener("click", () => {
            currentComparisonMode = "win_rates";
            updateTabStyles(tabWr);
            renderComparisonChart(parseChartData());
        });
    }
    if (tabTrades) {
        tabTrades.addEventListener("click", () => {
            currentComparisonMode = "trades";
            updateTabStyles(tabTrades);
            renderComparisonChart(parseChartData());
        });
    }

    // Theme Switcher observer & toggle click
    document.addEventListener("click", (e) => {
        if (e.target && (e.target.id === "theme-toggle" || e.target.closest("#theme-toggle"))) {
            setTimeout(renderAll, 60);
        }
    });

    const observer = new MutationObserver(() => {
        renderAll();
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

    // Table Real-Time Filter
    const searchInput = document.getElementById("strategySearchInput");
    if (searchInput) {
        searchInput.addEventListener("input", (e) => {
            const query = e.target.value.toLowerCase().trim();
            const rows = document.querySelectorAll("#strategyTableBody tr[data-strategy-row]");
            let visibleCount = 0;

            rows.forEach(row => {
                const name = row.getAttribute("data-strategy-name") || "";
                if (!query || name.toLowerCase().includes(query)) {
                    row.style.display = "";
                    visibleCount++;
                } else {
                    row.style.display = "none";
                }
            });

            const noMatchRow = document.getElementById("noStrategyMatchRow");
            if (noMatchRow) {
                if (visibleCount === 0 && rows.length > 0) {
                    noMatchRow.classList.remove("hidden");
                } else {
                    noMatchRow.classList.add("hidden");
                }
            }
        });
    }

    // Preset Pills autofill
    document.querySelectorAll("[data-preset-strategy]").forEach(btn => {
        btn.addEventListener("click", () => {
            const nameInput = document.querySelector("input[name='strategy_name']");
            if (nameInput) {
                nameInput.value = btn.getAttribute("data-preset-strategy");
                nameInput.focus();
            }
        });
    });

    // Strategy Modals (Edit & Delete)
    const editModal = document.getElementById("editStrategyModal");
    const deleteModal = document.getElementById("deleteStrategyModal");

    const closeModals = () => {
        if (editModal) editModal.classList.add("hidden");
        if (deleteModal) deleteModal.classList.add("hidden");
    };

    document.querySelectorAll("[data-close-modal]").forEach(btn => {
        btn.addEventListener("click", closeModals);
    });

    window.openEditStrategyModal = (id, name, description, isActive) => {
        if (!editModal) return;
        document.getElementById("editModalStrategyId").value = id;
        document.getElementById("editModalStrategyName").value = name || "";
        document.getElementById("editModalDescription").value = description || "";
        const activeCheckbox = document.getElementById("editModalIsActive");
        if (activeCheckbox) activeCheckbox.checked = isActive === true || isActive === "True";
        editModal.classList.remove("hidden");
    };

    window.openDeleteStrategyModal = (id, name) => {
        if (!deleteModal) return;
        document.getElementById("deleteModalStrategyId").value = id;
        document.getElementById("deleteModalStrategyName").textContent = name || "this strategy";
        deleteModal.classList.remove("hidden");
    };
});

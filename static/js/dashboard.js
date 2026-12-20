/**
 * Dashboard live Chart.js renderer & period filter updater.
 */
(function () {
  "use strict";

  const chartInstances = {};

  function destroyChart(key) {
    if (chartInstances[key]) {
      chartInstances[key].destroy();
      delete chartInstances[key];
    }
  }

  function renderCharts(data, symbol) {
    if (!window.Chart) return;
    const t = window.FinLedger.getThemeColors();
    const c = data.charts;

    Chart.defaults.color = t.text;
    Chart.defaults.font.family = 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif';

    // 1. Income vs Expense Bar Chart
    const iveEl = document.getElementById("incomeVsExpenseChart");
    if (iveEl) {
      destroyChart("ive");
      chartInstances.ive = new Chart(iveEl, {
        type: "bar",
        data: {
          labels: c.month_labels,
          datasets: [
            {
              label: "Income",
              data: c.monthly_income,
              backgroundColor: "rgba(16, 185, 129, 0.85)",
              borderRadius: 6,
              maxBarThickness: 20,
            },
            {
              label: "Expenses",
              data: c.monthly_expense,
              backgroundColor: "rgba(239, 68, 68, 0.82)",
              borderRadius: 6,
              maxBarThickness: 20,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "top", align: "end" },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${window.FinLedger.formatMoney(ctx.raw, symbol)}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false } },
            y: {
              beginAtZero: true,
              grid: { color: t.grid },
              ticks: { callback: (v) => symbol + Number(v).toLocaleString() },
            },
          },
        },
      });
    }

    // 2. Category-wise Expense Doughnut Chart
    const catEl = document.getElementById("categoryExpenseChart");
    if (catEl) {
      destroyChart("cat");
      const hasData = c.expense_categories.values.length > 0;
      chartInstances.cat = new Chart(catEl, {
        type: "doughnut",
        data: {
          labels: hasData ? c.expense_categories.labels : ["No expenses yet"],
          datasets: [
            {
              data: hasData ? c.expense_categories.values : [1],
              backgroundColor: hasData ? c.expense_categories.colors : ["#cbd5e1"],
              borderColor: t.border,
              borderWidth: 2,
              hoverOffset: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "66%",
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 11, padding: 12 } },
            tooltip: {
              callbacks: {
                label: (ctx) =>
                  hasData
                    ? `${ctx.label}: ${window.FinLedger.formatMoney(ctx.raw, symbol)}`
                    : "No expenses recorded for this month",
              },
            },
          },
        },
      });
    }

    // 3. Daily Expense Line Chart
    const lineEl = document.getElementById("monthlyExpenseLineChart");
    if (lineEl) {
      destroyChart("line");
      chartInstances.line = new Chart(lineEl, {
        type: "line",
        data: {
          labels: c.daily_labels,
          datasets: [
            {
              label: "Daily Spend",
              data: c.daily_expense,
              borderColor: "#4f46e5",
              backgroundColor: "rgba(79, 70, 229, 0.12)",
              fill: true,
              tension: 0.35,
              pointRadius: 2.5,
              pointHoverRadius: 5,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => `Spent: ${window.FinLedger.formatMoney(ctx.raw, symbol)}`,
              },
            },
          },
          scales: {
            x: { grid: { display: false } },
            y: {
              beginAtZero: true,
              grid: { color: t.grid },
              ticks: { callback: (v) => symbol + Number(v).toLocaleString() },
            },
          },
        },
      });
    }

    // 4. Savings Progress Stacked Bar Chart
    const savEl = document.getElementById("savingsProgressChart");
    if (savEl) {
      destroyChart("sav");
      const hasGoals = c.savings_goals.labels.length > 0;
      chartInstances.sav = new Chart(savEl, {
        type: "bar",
        data: {
          labels: hasGoals ? c.savings_goals.labels : ["No goals yet"],
          datasets: [
            {
              label: "Saved",
              data: hasGoals ? c.savings_goals.saved : [0],
              backgroundColor: "rgba(16, 185, 129, 0.85)",
              borderRadius: 6,
            },
            {
              label: "Remaining",
              data: hasGoals ? c.savings_goals.remaining : [100],
              backgroundColor: t.isDark ? "rgba(148, 163, 184, 0.2)" : "rgba(203, 213, 225, 0.7)",
              borderRadius: 6,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "top", align: "end" },
            tooltip: {
              callbacks: {
                label: (ctx) => `${ctx.dataset.label}: ${window.FinLedger.formatMoney(ctx.raw, symbol)}`,
              },
            },
          },
          scales: {
            x: {
              stacked: true,
              beginAtZero: true,
              grid: { color: t.grid },
              ticks: { callback: (v) => symbol + Number(v).toLocaleString() },
            },
            y: { stacked: true, grid: { display: false } },
          },
        },
      });
    }
  }

  window.renderFinLedgerDashboard = function (initialData, symbol, apiUrl) {
    let latestData = initialData;
    renderCharts(latestData, symbol);

    document.addEventListener("fl:theme-changed", () => {
      renderCharts(latestData, symbol);
    });

    const periodForm = document.getElementById("dashboardPeriodForm");
    if (periodForm && apiUrl) {
      periodForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const year = document.getElementById("dashYear").value;
        const month = document.getElementById("dashMonth").value;
        try {
          const res = await fetch(`${apiUrl}?year=${encodeURIComponent(year)}&month=${encodeURIComponent(month)}`);
          if (!res.ok) throw new Error("Failed");
          latestData = await res.json();
          const k = latestData.kpis;
          const setTxt = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val;
          };
          setTxt("kpiMonthIncome", window.FinLedger.formatMoney(k.month_income, symbol));
          setTxt("kpiMonthExpenses", window.FinLedger.formatMoney(k.month_expenses, symbol));
          setTxt("kpiBalance", window.FinLedger.formatMoney(k.current_balance, symbol));
          setTxt("kpiMonthSavings", window.FinLedger.formatMoney(k.month_savings, symbol));
          setTxt("kpiSavingsRate", `${k.savings_rate}% rate`);
          setTxt("kpiBudgetUsed", `${k.budget_used_pct}%`);
          setTxt("kpiBudgetSub", `${window.FinLedger.formatMoney(k.budget_spent, symbol)} of ${window.FinLedger.formatMoney(k.budget_total, symbol)}`);
          const bar = document.getElementById("kpiBudgetBar");
          if (bar) bar.style.width = `${Math.min(100, k.budget_used_pct)}%`;
          renderCharts(latestData, symbol);
          window.history.replaceState({}, "", `/dashboard?year=${year}&month=${month}`);
        } catch (err) {
          periodForm.submit();
        }
      });
    }
  };
})();

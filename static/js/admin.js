/**
 * Admin dashboard Chart.js visualizations.
 */
window.renderAdminCharts = function (stats) {
  if (!window.Chart) return;
  let roleChart, actChart;

  function draw() {
    const t = window.FinLedger.getThemeColors();
    Chart.defaults.color = t.text;

    const rEl = document.getElementById("adminRolesChart");
    if (rEl) {
      if (roleChart) roleChart.destroy();
      roleChart = new Chart(rEl, {
        type: "doughnut",
        data: {
          labels: stats.role_distribution.map((r) => r.display_name),
          datasets: [
            {
              data: stats.role_distribution.map((r) => r.cnt),
              backgroundColor: ["#4f46e5", "#10b981", "#0ea5e9"],
              borderColor: t.border,
              borderWidth: 2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "65%",
          plugins: { legend: { position: "bottom" } },
        },
      });
    }

    const aEl = document.getElementById("adminActivityChart");
    if (aEl) {
      if (actChart) actChart.destroy();
      actChart = new Chart(aEl, {
        type: "line",
        data: {
          labels: stats.activity_chart.labels,
          datasets: [
            {
              label: "Audit Events",
              data: stats.activity_chart.counts,
              borderColor: "#4f46e5",
              backgroundColor: "rgba(79, 70, 229, 0.14)",
              fill: true,
              tension: 0.35,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: t.grid } },
          },
        },
      });
    }
  }

  draw();
  document.addEventListener("fl:theme-changed", draw);
};

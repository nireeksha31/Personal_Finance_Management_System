/**
 * FinLedger core frontend script:
 * - Light / Dark theme toggle (persisted to localStorage + backend API)
 * - Responsive mobile sidebar drawer
 * - CSRF helper for fetch calls
 * - Generic confirmation prompt & alert auto-dismiss
 */
(function () {
  "use strict";

  const getCsrfToken = () => {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  };

  window.FinLedger = {
    getCsrfToken,
    formatMoney(amount, symbol = "₹") {
      const n = Number(amount || 0);
      const sign = n < 0 ? "-" : "";
      return `${sign}${symbol}${Math.abs(n).toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    },
    getThemeColors() {
      const isDark = document.documentElement.getAttribute("data-bs-theme") === "dark";
      return {
        isDark,
        text: isDark ? "#cbd5e1" : "#475569",
        grid: isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.08)",
        border: isDark ? "#111827" : "#ffffff",
      };
    },
  };

  function resolveTheme(pref) {
    if (pref === "system") {
      return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    return pref === "dark" ? "dark" : "light";
  }

  function applyTheme(theme) {
    const resolved = resolveTheme(theme);
    document.documentElement.setAttribute("data-bs-theme", resolved);
    const icon = document.getElementById("themeToggleIcon");
    if (icon) {
      icon.className = resolved === "dark" ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
    }
    document.dispatchEvent(new CustomEvent("fl:theme-changed", { detail: { theme: resolved } }));
  }

  document.addEventListener("DOMContentLoaded", () => {
    // Initialize theme icon
    const current = document.documentElement.getAttribute("data-bs-theme") || "light";
    applyTheme(current);

    // Theme toggle button
    const themeBtn = document.getElementById("themeToggleBtn");
    if (themeBtn) {
      themeBtn.addEventListener("click", () => {
        const next = document.documentElement.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
        localStorage.setItem("fl_theme", next);
        applyTheme(next);
        if (themeBtn.dataset.authenticated === "1") {
          fetch("/api/theme", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRF-Token": getCsrfToken(),
            },
            body: JSON.stringify({ theme: next }),
          }).catch(() => {});
        }
      });
    }

    // Mobile sidebar drawer
    const sidebar = document.getElementById("flSidebar");
    const backdrop = document.getElementById("flBackdrop");
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    if (sidebar && backdrop && toggleBtn) {
      const closeDrawer = () => {
        sidebar.classList.remove("open");
        backdrop.classList.remove("show");
      };
      toggleBtn.addEventListener("click", () => {
        sidebar.classList.toggle("open");
        backdrop.classList.toggle("show");
      });
      backdrop.addEventListener("click", closeDrawer);
    }

    // Confirmation handlers for destructive actions
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (e) => {
        const msg = form.getAttribute("data-confirm") || "Are you sure?";
        if (!window.confirm(msg)) {
          e.preventDefault();
        }
      });
    });

    // Auto-dismiss success/info toast alerts after 6 seconds
    document.querySelectorAll(".alert.fl-auto-dismiss").forEach((el) => {
      setTimeout(() => {
        if (window.bootstrap && bootstrap.Alert) {
          bootstrap.Alert.getOrCreateInstance(el).close();
        }
      }, 6000);
    });
  });
})();

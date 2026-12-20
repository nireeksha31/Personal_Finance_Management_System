/**
 * Helper utilities for edit modals, dynamic forms, statement preview, and page charts.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    // Generic modal populator using data-edit-* attributes
    document.querySelectorAll("[data-bs-toggle='modal'][data-populate]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetSel = btn.getAttribute("data-bs-target");
        const modal = targetSel ? document.querySelector(targetSel) : null;
        if (!modal) return;
        try {
          const payload = JSON.parse(btn.getAttribute("data-populate") || "{}");
          const form = modal.querySelector("form");
          if (form && payload._action) {
            form.setAttribute("action", payload._action);
          }
          Object.entries(payload).forEach(([key, val]) => {
            if (key === "_action") return;
            const field = modal.querySelector(`[name="${key}"]`);
            if (!field) return;
            if (field.type === "checkbox") {
              field.checked = Boolean(val);
            } else {
              field.value = val === null || val === undefined ? "" : String(val);
            }
          });
        } catch (err) {
          console.error("Failed to populate modal:", err);
        }
      });
    });

    // Live percentage sum tracker for Income Allocations form
    const allocInputs = document.querySelectorAll(".js-alloc-pct");
    const allocTotalEl = document.getElementById("allocTotalPct");
    const allocSaveBtn = document.getElementById("allocSaveBtn");
    if (allocInputs.length && allocTotalEl) {
      const recalc = () => {
        let sum = 0;
        allocInputs.forEach((inp) => {
          sum += parseFloat(inp.value || "0") || 0;
        });
        allocTotalEl.textContent = sum.toFixed(1) + "%";
        const ok = Math.abs(sum - 100) < 0.01;
        allocTotalEl.className = ok ? "badge text-bg-success fs-6" : "badge text-bg-danger fs-6";
        if (allocSaveBtn) allocSaveBtn.disabled = !ok;
      };
      allocInputs.forEach((inp) => inp.addEventListener("input", recalc));
      recalc();
    }

    // Bank statement preview: toggle select all non-duplicates & swap category dropdowns by type
    const selectAllChk = document.getElementById("previewSelectAll");
    if (selectAllChk) {
      selectAllChk.addEventListener("change", () => {
        document.querySelectorAll(".js-preview-include").forEach((chk) => {
          chk.checked = selectAllChk.checked;
        });
      });
    }
    document.querySelectorAll(".js-preview-type").forEach((sel) => {
      sel.addEventListener("change", () => {
        const idx = sel.dataset.idx;
        const catSel = document.getElementById(`cat_select_${idx}`);
        if (!catSel) return;
        const wantedType = sel.value;
        let firstMatch = null;
        catSel.querySelectorAll("option").forEach((opt) => {
          const match = opt.dataset.type === wantedType;
          opt.hidden = !match;
          if (match && !firstMatch) firstMatch = opt;
        });
        if (firstMatch && catSel.selectedOptions[0] && catSel.selectedOptions[0].dataset.type !== wantedType) {
          catSel.value = firstMatch.value;
        }
      });
    });

    // Categorization rule category dropdown filter by transaction type
    const ruleTypeSel = document.getElementById("ruleTxType");
    const ruleCatSel = document.getElementById("ruleCategoryId");
    if (ruleTypeSel && ruleCatSel) {
      const filterOpts = () => {
        const t = ruleTypeSel.value;
        let first = null;
        ruleCatSel.querySelectorAll("option").forEach((opt) => {
          const ok = opt.dataset.type === t;
          opt.hidden = !ok;
          if (ok && !first) first = opt;
        });
        if (first) ruleCatSel.value = first.value;
      };
      ruleTypeSel.addEventListener("change", filterOpts);
      filterOpts();
    }

    // Transaction edit modal: filter category options to match tx type
    const txTypeField = document.getElementById("txEditTypeBadge");
    if (txTypeField) {
      // handled per button click via data-tx-type
      document.querySelectorAll(".js-tx-edit-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const txType = btn.dataset.txType;
          txTypeField.textContent = txType === "income" ? "Income" : "Expense";
          txTypeField.className = txType === "income" ? "badge text-bg-success" : "badge text-bg-danger";
          const catSel = document.querySelector("#editTxModal select[name='category_id']");
          if (catSel) {
            catSel.querySelectorAll("option").forEach((opt) => {
              opt.hidden = opt.dataset.type !== txType;
            });
          }
        });
      });
    }
  });
})();

/* ==========================================================================
   Shared Plotly Theme Helpers & Dynamic Module 8 Filter Controller
   ========================================================================== */

const CHART_PALETTE = [
  "#2563eb",
  "#7c3aed",
  "#10b981",
  "#f59e0b",
  "#06b6d4",
  "#ec4899",
  "#6366f1",
  "#14b8a6",
];

function getPlotlyThemeLayout(extra = {}) {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fontColor = isDark ? "#e2e8f0" : "#1e293b";
  const gridColor = isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.07)";

  return Object.assign(
    {
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: "Plus Jakarta Sans, Inter, sans-serif", color: fontColor, size: 12 },
      margin: { t: 28, r: 20, b: 48, l: 56 },
      xaxis: { gridcolor: gridColor, zerolinecolor: gridColor },
      yaxis: { gridcolor: gridColor, zerolinecolor: gridColor },
      hoverlabel: {
        bgcolor: isDark ? "#1e293b" : "#0f172a",
        font: { color: "#ffffff", size: 12 },
      },
      legend: { orientation: "h", y: -0.22 },
    },
    extra
  );
}

function renderPlotlyChart(elementId, traces, layoutExtra = {}) {
  const el = document.getElementById(elementId);
  if (!el || typeof Plotly === "undefined") return;
  const layout = getPlotlyThemeLayout(layoutExtra);
  Plotly.react(el, traces, layout, { responsive: true, displayModeBar: false });
}

/* Module 8: Global Filter Bar State & Population */
const RetailFilters = {
  initialized: false,

  getParams() {
    const params = new URLSearchParams();
    const fields = [
      ["start_date", "filterStartDate"],
      ["end_date", "filterEndDate"],
      ["category", "filterCategory"],
      ["customer_id", "filterCustomer"],
      ["region", "filterRegion"],
      ["payment_method", "filterPayment"],
    ];
    fields.forEach(([key, id]) => {
      const el = document.getElementById(id);
      if (el && el.value && el.value !== "ALL") {
        params.set(key, el.value);
      }
    });
    return params;
  },

  getQueryString(extraParams = {}) {
    const params = this.getParams();
    Object.entries(extraParams).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") {
        params.set(k, v);
      }
    });
    return params.toString();
  },

  async init(onFilterChange) {
    const bar = document.getElementById("globalFilterBar");
    if (!bar) return;

    try {
      const resp = await fetch("/api/filters");
      const opts = await resp.json();

      const startEl = document.getElementById("filterStartDate");
      const endEl = document.getElementById("filterEndDate");
      if (startEl && opts.min_date) startEl.value = opts.min_date;
      if (endEl && opts.max_date) endEl.value = opts.max_date;

      const catEl = document.getElementById("filterCategory");
      if (catEl && opts.categories) {
        catEl.innerHTML = '<option value="ALL">All Categories</option>' +
          opts.categories.map((c) => `<option value="${c}">${c}</option>`).join("");
      }

      const regEl = document.getElementById("filterRegion");
      if (regEl && opts.regions) {
        regEl.innerHTML = '<option value="ALL">All Regions</option>' +
          opts.regions.map((r) => `<option value="${r}">${r}</option>`).join("");
      }

      const payEl = document.getElementById("filterPayment");
      if (payEl && opts.payment_methods) {
        payEl.innerHTML = '<option value="ALL">All Methods</option>' +
          opts.payment_methods.map((p) => `<option value="${p}">${p}</option>`).join("");
      }

      const custEl = document.getElementById("filterCustomer");
      if (custEl && opts.customers) {
        custEl.innerHTML = '<option value="ALL">All Customers</option>' +
          opts.customers.map((c) => `<option value="${c.customer_id}">${c.customer_id} — ${c.customer_name}</option>`).join("");
      }

      const trigger = () => {
        if (typeof onFilterChange === "function") onFilterChange();
      };

      ["filterStartDate", "filterEndDate", "filterCategory", "filterCustomer", "filterRegion", "filterPayment"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("change", trigger);
      });

      const applyBtn = document.getElementById("applyFiltersBtn");
      if (applyBtn) applyBtn.addEventListener("click", trigger);

      const resetBtn = document.getElementById("resetFiltersBtn");
      if (resetBtn) {
        resetBtn.addEventListener("click", () => {
          if (startEl) startEl.value = opts.min_date || "";
          if (endEl) endEl.value = opts.max_date || "";
          if (catEl) catEl.value = "ALL";
          if (custEl) custEl.value = "ALL";
          if (regEl) regEl.value = "ALL";
          if (payEl) payEl.value = "ALL";
          trigger();
        });
      }

      this.initialized = true;
      trigger();
    } catch (err) {
      console.error("Failed to initialize filters:", err);
      if (typeof onFilterChange === "function") onFilterChange();
    }
  },
};

/* ==========================================================================
   Core UI Utilities: Theme Toggle, Sidebar, Global Search, Toast Alerts
   ========================================================================== */

(function () {
  const savedTheme = localStorage.getItem("retail_theme") || "light";
  document.documentElement.setAttribute("data-theme", savedTheme);
})();

document.addEventListener("DOMContentLoaded", function () {
  const themeBtn = document.getElementById("themeToggleBtn");
  const themeIcon = document.getElementById("themeToggleIcon");

  function syncThemeIcon() {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    if (themeIcon) {
      themeIcon.className = isDark ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
    }
  }
  syncThemeIcon();

  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("retail_theme", next);
      syncThemeIcon();
      window.dispatchEvent(new CustomEvent("retail:themeChanged", { detail: { theme: next } }));
    });
  }

  // Mobile sidebar drawer
  const sidebar = document.getElementById("appSidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const toggleBtn = document.getElementById("sidebarToggleBtn");

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove("show");
    if (backdrop) backdrop.classList.remove("show");
  }

  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", function () {
      sidebar.classList.toggle("show");
      if (backdrop) backdrop.classList.toggle("show");
    });
  }
  if (backdrop) {
    backdrop.addEventListener("click", closeSidebar);
  }

  // Global Table Search inside topbar
  const globalSearch = document.getElementById("globalTableSearch");
  if (globalSearch) {
    globalSearch.addEventListener("input", function () {
      const q = this.value.trim().toLowerCase();
      document.querySelectorAll("table.searchable-table tbody tr").forEach((tr) => {
        const text = tr.innerText.toLowerCase();
        tr.style.display = !q || text.includes(q) ? "" : "none";
      });
    });
  }

  // Live DB health check pill
  const dbBadge = document.getElementById("dbStatusBadge");
  if (dbBadge) {
    fetch("/api/health")
      .then((r) => r.json())
      .then((data) => {
        if (data.status === "ok") {
          dbBadge.className = "badge rounded-pill badge-soft-green px-3 py-2 d-none d-md-inline-flex align-items-center gap-1";
          dbBadge.innerHTML = '<i class="bi bi-database-check"></i> MySQL Connected';
        } else {
          dbBadge.className = "badge rounded-pill badge-soft-amber px-3 py-2 d-none d-md-inline-flex align-items-center gap-1";
          dbBadge.innerHTML = '<i class="bi bi-exclamation-triangle"></i> DB Check Needed';
        }
      })
      .catch(() => {});
  }
});

function formatCurrency(val) {
  const num = Number(val || 0);
  return "$" + num.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatNumber(val) {
  return Number(val || 0).toLocaleString("en-US");
}

function showToast(message, variant = "primary") {
  let container = document.getElementById("toastContainer");
  if (!container) {
    container = document.createElement("div");
    container.id = "toastContainer";
    container.className = "toast-container position-fixed bottom-0 end-0 p-3";
    container.style.zIndex = "1080";
    document.body.appendChild(container);
  }
  const el = document.createElement("div");
  el.className = `toast align-items-center text-bg-${variant} border-0 show mb-2`;
  el.setAttribute("role", "alert");
  el.innerHTML = `
    <div class="d-flex">
      <div class="toast-body">${message}</div>
      <button type="button" class="btn-close btn-close-white me-2 m-auto" onclick="this.closest('.toast').remove()"></button>
    </div>
  `;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4500);
}

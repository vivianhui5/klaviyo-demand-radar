// Renders the shared sidebar for every mockup page and wires up demo-only
// interactions (action buttons, toasts). Static mockups only: no network calls.
(function () {
  const NAV = [
    {
      label: "Monitor",
      items: [
        { id: "overview", href: "overview.html", icon: "ti-layout-dashboard", text: "Overview" },
        { id: "products", href: "sku-calm.html", icon: "ti-package", text: "Products", count: 3 },
        { id: "backtest", href: "backtest.html", icon: "ti-chart-line", text: "Forecast accuracy" },
      ],
    },
    {
      label: "Act",
      items: [
        { id: "actions", href: "activity.html", icon: "ti-bolt", text: "Actions log" },
        { id: "purchase-orders", href: "purchase-order.html", icon: "ti-file-invoice", text: "Purchase orders" },
      ],
    },
    {
      label: "Setup",
      items: [{ id: "connect", href: "connect.html", icon: "ti-plug-connected", text: "Klaviyo connection" }],
    },
  ];

  function renderSidebar(active) {
    const groups = NAV.map(
      (g) => `
      <div class="nav-group">
        <div class="nav-label">${g.label}</div>
        <nav class="nav">
          ${g.items
            .map(
              (i) => `<a href="${i.href}" class="${i.id === active ? "active" : ""}">
                <i class="ti ${i.icon}" aria-hidden="true"></i>${i.text}
                ${i.count ? `<span class="count">${i.count}</span>` : ""}
              </a>`
            )
            .join("")}
        </nav>
      </div>`
    ).join("");

    return `
      <div class="brand">
        <span class="brand-mark"><i class="ti ti-radar-2" aria-hidden="true"></i></span>
        <span>Demand Radar<small>for Klaviyo</small></span>
      </div>
      <div class="nav-search"><i class="ti ti-search" aria-hidden="true"></i>Search products</div>
      ${groups}
      <div class="sidebar-foot">
        <div class="account">
          <span class="avatar">NT</span>
          <div><div style="font-weight:500;font-size:13px">Northtrail Outfitters</div>
          <div class="subtle">Demo account</div></div>
        </div>
        <div class="conn"><span class="dot"></span>Klaviyo connected · synced 2 min ago</div>
      </div>`;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const side = document.querySelector("[data-sidebar]");
    if (side) side.innerHTML = renderSidebar(document.body.dataset.page);

    const toast = document.createElement("div");
    toast.className = "toast";
    toast.setAttribute("role", "status");
    document.body.appendChild(toast);
    let timer;
    function show(msg) {
      toast.innerHTML = `<i class="ti ti-check" aria-hidden="true"></i>${msg}`;
      toast.classList.add("show");
      clearTimeout(timer);
      timer = setTimeout(() => toast.classList.remove("show"), 2600);
    }

    document.querySelectorAll("[data-toast]").forEach((btn) => {
      btn.addEventListener("click", () => {
        show(btn.dataset.toast);
        if (btn.dataset.done) {
          btn.textContent = btn.dataset.done;
          btn.classList.add("done");
        }
      });
    });
  });

  // Shared chart palette (canvas can't read CSS variables).
  window.DR = {
    ink: "#1d1e20",
    ink2: "#5c5c61",
    grid: "#ededef",
    blue: "#155fea",
    orange: "#155fea",
    gray: "#a6a6ab",
    green: "#3d7a1a",
    days(n, startOffset) {
      const out = [];
      for (let i = 0; i < n; i++) {
        const d = startOffset + i;
        out.push(d === 0 ? "Today" : d % 7 === 0 ? (d > 0 ? "+" : "") + d + "d" : "");
      }
      return out;
    },
    baseOptions(yTitle) {
      return {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false } },
        scales: {
          x: { grid: { display: false }, ticks: { color: "#8b8b90", autoSkip: false, maxRotation: 0, font: { family: "-apple-system, BlinkMacSystemFont, sans-serif" } } },
          y: {
            grid: { color: "#ecebe8" },
            border: { display: false },
            ticks: { color: "#8b8b90", font: { family: "-apple-system, BlinkMacSystemFont, sans-serif" } },
            title: { display: !!yTitle, text: yTitle, color: "#8b8b90", font: { family: "-apple-system, BlinkMacSystemFont, sans-serif" } },
          },
        },
      };
    },
  };
})();

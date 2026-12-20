/* =====================================================================
   Karakoram Kitchen — Admin Dashboard Controller
   ===================================================================== */

(async () => {
  const ORDER_STATUSES = [
    "Pending",
    "Confirmed",
    "Preparing",
    "Out for Delivery",
    "Delivered",
    "Cancelled",
  ];

  const ctx = await KK.init({ skipChrome: true });
  if (!ctx.user || ctx.user.role !== "admin") {
    document.getElementById("admin-gate").style.display = "flex";
    return;
  }

  document.getElementById("admin-app").style.display = "grid";
  document.getElementById("admin-user-label").textContent = ctx.user.full_name;

  let categories = [];
  let products = [];
  let customers = [];
  let orders = [];
  let currentTab = "overview";

  const modalBackdrop = document.getElementById("admin-modal-backdrop");
  const modalTitle = document.getElementById("admin-modal-title");
  const modalBody = document.getElementById("admin-modal-body");

  function openModal(title, html) {
    modalTitle.textContent = title;
    modalBody.innerHTML = html;
    modalBackdrop.classList.add("open");
  }

  function closeModal() {
    modalBackdrop.classList.remove("open");
    modalBody.innerHTML = "";
  }

  document.getElementById("admin-modal-close").addEventListener("click", closeModal);
  modalBackdrop.addEventListener("click", (e) => {
    if (e.target === modalBackdrop) closeModal();
  });

  document.getElementById("admin-menu-toggle").addEventListener("click", () => {
    document.getElementById("admin-sidebar").classList.toggle("open");
  });

  document.getElementById("admin-logout").addEventListener("click", async () => {
    await KK.api("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });

  const TITLES = {
    overview: "Dashboard Overview",
    orders: "Orders Management",
    products: "Products & Menu Items",
    categories: "Menu Categories",
    customers: "Registered Customers",
    settings: "Restaurant Settings",
  };

  function switchTab(tab) {
    currentTab = tab;
    document.querySelectorAll(".admin-nav-btn[data-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
    document.querySelectorAll(".admin-tab").forEach((s) => {
      s.classList.toggle("active", s.id === `tab-${tab}`);
    });
    document.getElementById("admin-page-title").textContent = TITLES[tab] || "Dashboard";
    document.getElementById("admin-sidebar").classList.remove("open");
    refreshTab(tab);
  }

  document.querySelectorAll(".admin-nav-btn[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.getElementById("jump-all-orders").addEventListener("click", () => switchTab("orders"));
  document.getElementById("admin-refresh-btn").addEventListener("click", () => {
    refreshTab(currentTab);
    KK.toast("Data refreshed.");
  });

  /* ---------- OVERVIEW ---------- */
  async function loadOverview() {
    const res = await KK.api("/api/admin/overview");
    const m = res.metrics;
    document.getElementById("kpi-revenue").textContent = KK.formatPKR(m.revenue);
    document.getElementById("kpi-orders").textContent = String(m.total_orders);
    document.getElementById("kpi-active-orders").textContent = String(m.active_orders);
    document.getElementById("badge-active-orders").textContent = String(m.active_orders);
    document.getElementById("kpi-products").textContent = `${m.active_products} / ${m.total_products}`;
    document.getElementById("kpi-categories").textContent = String(m.total_categories);
    document.getElementById("kpi-customers").textContent = String(m.total_customers);

    const statusWrap = document.getElementById("overview-status-bars");
    const totalOrders = Math.max(1, m.total_orders);
    statusWrap.innerHTML = ORDER_STATUSES.map((s) => {
      const cnt = res.status_counts[s] || 0;
      const pct = m.total_orders ? Math.round((cnt / totalOrders) * 100) : 0;
      return `
        <div class="bar-row">
          <div class="bar-meta">
            <span>${KK.esc(s)}</span>
            <span class="tabular">${cnt} (${pct}%)</span>
          </div>
          <div class="bar-track"><div class="bar-fill" style="width:${pct}%;"></div></div>
        </div>
      `;
    }).join("");

    const catWrap = document.getElementById("overview-category-bars");
    const maxVal = Math.max(1, ...res.category_breakdown.map((c) => Number(c.revenue || 0)));
    const hasRev = res.category_breakdown.some((c) => Number(c.revenue) > 0);
    catWrap.innerHTML = res.category_breakdown.length
      ? res.category_breakdown
          .map((c) => {
            const pct = hasRev
              ? Math.round((Number(c.revenue) / maxVal) * 100)
              : Math.min(100, c.dish_count * 25);
            return `
              <div class="bar-row">
                <div class="bar-meta">
                  <span>${KK.esc(c.category)} <small class="muted">(${c.dish_count} dishes)</small></span>
                  <span class="tabular">${KK.formatPKR(c.revenue)}</span>
                </div>
                <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:linear-gradient(90deg,var(--kk-emerald),#358471);"></div></div>
              </div>
            `;
          })
          .join("")
      : `<p class="muted">No categories yet.</p>`;

    const recentWrap = document.getElementById("overview-recent-orders");
    if (!res.recent_orders.length) {
      recentWrap.innerHTML = `<div style="padding:36px;text-align:center;" class="muted">No orders yet. Orders placed by customers on the storefront will appear here in real time.</div>`;
    } else {
      recentWrap.innerHTML = buildOrdersTableHtml(res.recent_orders);
      bindOrderTableEvents(recentWrap);
    }
  }

  /* ---------- ORDERS ---------- */
  function buildOrdersTableHtml(list) {
    return `
      <table class="data-table">
        <thead>
          <tr>
            <th>Order #</th>
            <th>Customer</th>
            <th>Items</th>
            <th>Total</th>
            <th>Status</th>
            <th>Date</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          ${list
            .map(
              (o) => `
            <tr>
              <td><strong class="tabular">${KK.esc(o.order_number)}</strong><div style="font-size:0.75rem;" class="muted">${KK.esc(o.fulfillment_type)}</div></td>
              <td>
                <strong>${KK.esc(o.customer_name)}</strong>
                <div style="font-size:0.76rem;" class="muted">${KK.esc(o.customer_phone)}</div>
              </td>
              <td>${o.items.reduce((s, i) => s + Number(i.quantity), 0)} item(s)</td>
              <td><strong class="tabular">${KK.formatPKR(o.total_amount)}</strong></td>
              <td>
                <select class="status-select" data-order-status="${o.id}">
                  ${ORDER_STATUSES.map(
                    (s) => `<option value="${s}" ${o.status === s ? "selected" : ""}>${s}</option>`
                  ).join("")}
                </select>
              </td>
              <td style="font-size:0.8rem;" class="muted">${KK.formatDate(o.created_at)}</td>
              <td><button type="button" class="btn btn-outline btn-sm" data-view-order="${o.id}">Details</button></td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  function bindOrderTableEvents(container) {
    container.querySelectorAll("[data-order-status]").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          await KK.api(`/api/admin/orders/${sel.dataset.orderStatus}/status`, {
            method: "PUT",
            body: { status: sel.value },
          });
          KK.toast(`Order updated to ${sel.value}.`);
          loadOverview();
          if (currentTab === "orders") loadOrders();
        } catch (err) {
          KK.toast(err.message, "error");
        }
      });
    });
    container.querySelectorAll("[data-view-order]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const res = await KK.api(`/api/orders/${btn.dataset.viewOrder}`);
        const o = res.order;
        openModal(
          `Order ${o.order_number}`,
          `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
            <span class="badge ${KK.statusBadgeClass(o.status)}">${KK.esc(o.status)}</span>
            <span class="muted" style="font-size:0.84rem;">${KK.formatDate(o.created_at)}</span>
          </div>
          <div style="background:var(--kk-bg);border:1px solid var(--kk-border);border-radius:10px;padding:14px;margin-bottom:16px;font-size:0.88rem;">
            <div><strong>Customer:</strong> ${KK.esc(o.customer_name)} (${KK.esc(o.customer_email)})</div>
            <div><strong>Phone:</strong> ${KK.esc(o.customer_phone)}</div>
            <div><strong>Address:</strong> ${KK.esc(o.delivery_address)}, ${KK.esc(o.delivery_city)}</div>
            <div><strong>Fulfillment:</strong> ${KK.esc(o.fulfillment_type)} &bull; <strong>Payment:</strong> ${KK.esc(o.payment_method)}</div>
            ${o.special_notes ? `<div><strong>Notes:</strong> ${KK.esc(o.special_notes)}</div>` : ""}
          </div>
          <table class="data-table" style="margin-bottom:14px;">
            <thead><tr><th>Dish</th><th>Qty</th><th>Unit</th><th>Line Total</th></tr></thead>
            <tbody>
              ${o.items
                .map(
                  (i) => `
                <tr>
                  <td><strong>${KK.esc(i.product_name)}</strong>${i.notes ? `<div class="muted" style="font-size:0.75rem;">Note: ${KK.esc(i.notes)}</div>` : ""}</td>
                  <td>${i.quantity}</td>
                  <td class="tabular">${KK.formatPKR(i.unit_price)}</td>
                  <td class="tabular"><strong>${KK.formatPKR(i.line_total)}</strong></td>
                </tr>
              `
                )
                .join("")}
            </tbody>
          </table>
          <div class="summary-row"><span>Subtotal</span><strong class="tabular">${KK.formatPKR(o.subtotal)}</strong></div>
          <div class="summary-row"><span>Delivery Fee</span><strong class="tabular">${KK.formatPKR(o.delivery_fee)}</strong></div>
          <div class="summary-row total"><span>Total Amount</span><span class="tabular">${KK.formatPKR(o.total_amount)}</span></div>
        `
        );
      });
    });
  }

  async function loadOrders() {
    const status = document.getElementById("orders-status-filter").value;
    const search = document.getElementById("orders-search").value.trim();
    const qs = new URLSearchParams();
    if (status && status !== "All") qs.set("status", status);
    if (search) qs.set("search", search);
    const res = await KK.api(`/api/admin/orders?${qs.toString()}`);
    orders = res.orders || [];
    const wrap = document.getElementById("admin-orders-table");
    if (!orders.length) {
      wrap.innerHTML = `<div style="padding:40px;text-align:center;" class="muted">No matching orders found.</div>`;
      return;
    }
    wrap.innerHTML = buildOrdersTableHtml(orders);
    bindOrderTableEvents(wrap);
  }

  document.getElementById("orders-status-filter").addEventListener("change", loadOrders);
  let orderSearchTimer = null;
  document.getElementById("orders-search").addEventListener("input", () => {
    clearTimeout(orderSearchTimer);
    orderSearchTimer = setTimeout(loadOrders, 220);
  });

  /* ---------- PRODUCTS ---------- */
  async function loadCategoriesAndProducts() {
    const [cRes, pRes] = await Promise.all([
      KK.api("/api/admin/categories"),
      KK.api("/api/admin/products"),
    ]);
    categories = cRes.categories || [];
    products = pRes.products || [];

    const filterSel = document.getElementById("products-cat-filter");
    const prev = filterSel.value;
    filterSel.innerHTML =
      `<option value="all">All Categories</option>` +
      categories.map((c) => `<option value="${c.id}">${KK.esc(c.name)}</option>`).join("");
    if (prev && [...filterSel.options].some((o) => o.value === prev)) {
      filterSel.value = prev;
    }
    renderProductsTable();
    renderCategoriesTable();
  }

  function renderProductsTable() {
    const search = document.getElementById("products-search").value.trim().toLowerCase();
    const catId = document.getElementById("products-cat-filter").value;
    const filtered = products.filter((p) => {
      if (catId !== "all" && String(p.category_id) !== catId) return false;
      if (search && !`${p.name} ${p.category_name} ${p.description}`.toLowerCase().includes(search)) return false;
      return true;
    });

    const wrap = document.getElementById("admin-products-table");
    if (!filtered.length) {
      wrap.innerHTML = `<div style="padding:40px;text-align:center;" class="muted">No dishes match your filter. Click "+ Add New Dish" to add one.</div>`;
      return;
    }

    wrap.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Dish</th>
            <th>Category</th>
            <th>Price</th>
            <th>Spice</th>
            <th>Available</th>
            <th>Featured</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered
            .map(
              (p) => `
            <tr>
              <td>
                <div class="table-dish">
                  <img src="${KK.esc(p.image_url)}" alt="${KK.esc(p.name)}" />
                  <div>
                    <strong>${KK.esc(p.name)}</strong>
                    <span>${KK.esc(p.serving_size || "")} &bull; ${p.prep_time_mins} mins</span>
                  </div>
                </div>
              </td>
              <td>${KK.esc(p.category_name)}</td>
              <td class="tabular"><strong>${KK.formatPKR(p.price)}</strong></td>
              <td><span class="badge badge-muted">${KK.esc(p.spice_level)}</span></td>
              <td>
                <label class="toggle-switch">
                  <input type="checkbox" data-toggle-avail="${p.id}" ${p.is_available ? "checked" : ""} />
                  <span class="toggle-slider"></span>
                </label>
              </td>
              <td>
                <label class="toggle-switch">
                  <input type="checkbox" data-toggle-feat="${p.id}" ${p.is_featured ? "checked" : ""} />
                  <span class="toggle-slider"></span>
                </label>
              </td>
              <td>
                <div class="table-actions">
                  <button type="button" class="btn btn-outline btn-sm" data-edit-product="${p.id}">Edit</button>
                  <button type="button" class="btn btn-danger btn-sm" data-del-product="${p.id}">Delete</button>
                </div>
              </td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;

    wrap.querySelectorAll("[data-toggle-avail]").forEach((inp) => {
      inp.addEventListener("change", async () => {
        try {
          await KK.api(`/api/admin/products/${inp.dataset.toggleAvail}`, {
            method: "PUT",
            body: { is_available: inp.checked },
          });
          KK.toast(inp.checked ? "Dish marked available." : "Dish marked unavailable.");
          await loadCategoriesAndProducts();
        } catch (err) {
          KK.toast(err.message, "error");
        }
      });
    });

    wrap.querySelectorAll("[data-toggle-feat]").forEach((inp) => {
      inp.addEventListener("change", async () => {
        try {
          await KK.api(`/api/admin/products/${inp.dataset.toggleFeat}`, {
            method: "PUT",
            body: { is_featured: inp.checked },
          });
          KK.toast(inp.checked ? "Added to featured dishes." : "Removed from featured.");
          await loadCategoriesAndProducts();
        } catch (err) {
          KK.toast(err.message, "error");
        }
      });
    });

    wrap.querySelectorAll("[data-edit-product]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = products.find((x) => x.id === Number(btn.dataset.editProduct));
        if (p) openProductModal(p);
      });
    });

    wrap.querySelectorAll("[data-del-product]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const p = products.find((x) => x.id === Number(btn.dataset.delProduct));
        if (!p || !confirm(`Delete "${p.name}" from the menu?`)) return;
        try {
          await KK.api(`/api/admin/products/${p.id}`, { method: "DELETE" });
          KK.toast("Dish deleted.");
          await loadCategoriesAndProducts();
        } catch (err) {
          KK.toast(err.message, "error");
        }
      });
    });
  }

  function openProductModal(existing = null) {
    const isEdit = Boolean(existing);
    const defaultImg = existing ? existing.image_url : "/static/images/dish-mamtu.jpg";
    openModal(
      isEdit ? `Edit Dish: ${existing.name}` : "Add New Menu Dish",
      `
      <div id="prod-modal-alert"></div>
      <form id="prod-form" class="form-grid">
        <div class="form-group full">
          <label class="form-label">Dish Photo</label>
          <div class="upload-box">
            <img id="pf-preview" class="upload-preview" src="${KK.esc(defaultImg)}" alt="Preview" />
            <div style="flex:1;min-width:0;">
              <input id="pf-file" type="file" accept="image/jpeg,image/png,image/webp,image/gif" style="margin-bottom:8px;max-width:100%;" />
              <input id="pf-image-url" class="form-control" style="height:36px;font-size:0.82rem;" value="${KK.esc(defaultImg)}" placeholder="/static/images/..." required />
              <div style="font-size:0.74rem;" class="muted">Upload a real JPG/PNG/WEBP photo (max 5 MB) or paste an image URL.</div>
            </div>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="pf-name">Dish Name</label>
          <input id="pf-name" class="form-control" value="${KK.esc(existing?.name || "")}" required />
        </div>
        <div class="form-group">
          <label class="form-label" for="pf-cat">Category</label>
          <select id="pf-cat" class="form-control" required>
            ${categories
              .map(
                (c) => `<option value="${c.id}" ${existing?.category_id === c.id ? "selected" : ""}>${KK.esc(c.name)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="pf-price">Price (PKR)</label>
          <input id="pf-price" type="number" min="0" class="form-control" value="${existing ? existing.price : ""}" required />
        </div>
        <div class="form-group">
          <label class="form-label" for="pf-prep">Prep Time (mins)</label>
          <input id="pf-prep" type="number" min="5" max="180" class="form-control" value="${existing?.prep_time_mins ?? 25}" />
        </div>
        <div class="form-group">
          <label class="form-label" for="pf-spice">Spice Level</label>
          <select id="pf-spice" class="form-control">
            ${["None", "Mild", "Medium", "Hot"]
              .map((s) => `<option value="${s}" ${(existing?.spice_level || "Medium") === s ? "selected" : ""}>${s}</option>`)
              .join("")}
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="pf-serving">Serving Size</label>
          <input id="pf-serving" class="form-control" value="${KK.esc(existing?.serving_size || "1 Serving")}" />
        </div>
        <div class="form-group full">
          <label class="form-label" for="pf-desc">Description</label>
          <textarea id="pf-desc" class="form-control" required placeholder="Describe key ingredients, cooking method, and sides...">${KK.esc(existing?.description || "")}</textarea>
        </div>
        <div class="form-group full" style="flex-direction:row;flex-wrap:wrap;gap:18px;align-items:center;">
          <label style="display:inline-flex;align-items:center;gap:8px;font-weight:600;font-size:0.88rem;cursor:pointer;">
            <input type="checkbox" id="pf-avail" ${existing ? (existing.is_available ? "checked" : "") : "checked"} /> Available
          </label>
          <label style="display:inline-flex;align-items:center;gap:8px;font-weight:600;font-size:0.88rem;cursor:pointer;">
            <input type="checkbox" id="pf-feat" ${existing?.is_featured ? "checked" : ""} /> Featured on Home
          </label>
          <label style="display:inline-flex;align-items:center;gap:8px;font-weight:600;font-size:0.88rem;cursor:pointer;">
            <input type="checkbox" id="pf-veg" ${existing?.is_vegetarian ? "checked" : ""} /> Vegetarian
          </label>
        </div>
        <div class="form-group full" style="flex-direction:row;justify-content:flex-end;gap:10px;margin-top:6px;">
          <button type="button" class="btn btn-outline" id="pf-cancel">Cancel</button>
          <button type="submit" class="btn btn-primary" id="pf-save">${isEdit ? "Save Changes" : "Create Dish"}</button>
        </div>
      </form>
    `
    );

    const preview = document.getElementById("pf-preview");
    const urlInput = document.getElementById("pf-image-url");
    urlInput.addEventListener("input", () => {
      if (urlInput.value.trim()) preview.src = urlInput.value.trim();
    });

    document.getElementById("pf-file").addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      if (file.size > 5 * 1024 * 1024) {
        KK.toast("Image must be under 5 MB.", "error");
        return;
      }
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          const up = await KK.api("/api/admin/upload", {
            method: "POST",
            body: { data_url: reader.result },
          });
          urlInput.value = up.url;
          preview.src = up.url;
          KK.toast("Photo uploaded successfully.");
        } catch (err) {
          KK.toast(err.message, "error");
        }
      };
      reader.readAsDataURL(file);
    });

    document.getElementById("pf-cancel").addEventListener("click", closeModal);
    document.getElementById("prod-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertEl = document.getElementById("prod-modal-alert");
      alertEl.innerHTML = "";
      const payload = {
        name: document.getElementById("pf-name").value.trim(),
        category_id: Number(document.getElementById("pf-cat").value),
        price: Number(document.getElementById("pf-price").value),
        prep_time_mins: Number(document.getElementById("pf-prep").value),
        spice_level: document.getElementById("pf-spice").value,
        serving_size: document.getElementById("pf-serving").value.trim(),
        description: document.getElementById("pf-desc").value.trim(),
        image_url: urlInput.value.trim(),
        is_available: document.getElementById("pf-avail").checked,
        is_featured: document.getElementById("pf-feat").checked,
        is_vegetarian: document.getElementById("pf-veg").checked,
      };
      try {
        if (isEdit) {
          await KK.api(`/api/admin/products/${existing.id}`, { method: "PUT", body: payload });
          KK.toast("Dish updated.");
        } else {
          await KK.api("/api/admin/products", { method: "POST", body: payload });
          KK.toast("New dish added to the menu.");
        }
        closeModal();
        await loadCategoriesAndProducts();
      } catch (err) {
        alertEl.innerHTML = `<div class="alert alert-error">${KK.esc(err.message)}</div>`;
      }
    });
  }

  document.getElementById("btn-add-product").addEventListener("click", () => {
    if (!categories.length) {
      KK.toast("Create a category first before adding dishes.", "error");
      return;
    }
    openProductModal(null);
  });
  document.getElementById("products-search").addEventListener("input", renderProductsTable);
  document.getElementById("products-cat-filter").addEventListener("change", renderProductsTable);

  /* ---------- CATEGORIES ---------- */
  function renderCategoriesTable() {
    const wrap = document.getElementById("admin-categories-table");
    if (!categories.length) {
      wrap.innerHTML = `<div style="padding:40px;text-align:center;" class="muted">No categories created yet.</div>`;
      return;
    }
    wrap.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Order</th>
            <th>Category Name</th>
            <th>Description</th>
            <th>Dishes</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${categories
            .map(
              (c) => `
            <tr>
              <td class="tabular">${c.display_order}</td>
              <td><strong>${KK.esc(c.name)}</strong><div class="muted" style="font-size:0.75rem;">/${KK.esc(c.slug)}</div></td>
              <td style="max-width:340px;" class="muted">${KK.esc(c.description || "—")}</td>
              <td><span class="badge badge-muted">${c.product_count} dish(es)</span></td>
              <td><span class="badge ${c.is_active ? "badge-success" : "badge-danger"}">${c.is_active ? "Active" : "Hidden"}</span></td>
              <td>
                <div class="table-actions">
                  <button type="button" class="btn btn-outline btn-sm" data-edit-cat="${c.id}">Edit</button>
                  <button type="button" class="btn btn-danger btn-sm" data-del-cat="${c.id}">Delete</button>
                </div>
              </td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;

    wrap.querySelectorAll("[data-edit-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const c = categories.find((x) => x.id === Number(btn.dataset.editCat));
        if (c) openCategoryModal(c);
      });
    });

    wrap.querySelectorAll("[data-del-cat]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const c = categories.find((x) => x.id === Number(btn.dataset.delCat));
        if (!c || !confirm(`Delete category "${c.name}"?`)) return;
        try {
          await KK.api(`/api/admin/categories/${c.id}`, { method: "DELETE" });
          KK.toast("Category deleted.");
          await loadCategoriesAndProducts();
        } catch (err) {
          KK.toast(err.message, "error");
        }
      });
    });
  }

  function openCategoryModal(existing = null) {
    const isEdit = Boolean(existing);
    openModal(
      isEdit ? `Edit Category: ${existing.name}` : "Add New Category",
      `
      <div id="cat-modal-alert"></div>
      <form id="cat-form" style="display:grid;gap:14px;">
        <div class="form-group">
          <label class="form-label" for="cf-name">Category Name</label>
          <input id="cf-name" class="form-control" value="${KK.esc(existing?.name || "")}" required />
        </div>
        <div class="form-group">
          <label class="form-label" for="cf-desc">Short Description</label>
          <textarea id="cf-desc" class="form-control">${KK.esc(existing?.description || "")}</textarea>
        </div>
        <div class="form-grid">
          <div class="form-group">
            <label class="form-label" for="cf-order">Display Order</label>
            <input id="cf-order" type="number" class="form-control" value="${existing?.display_order ?? categories.length + 1}" />
          </div>
          <div class="form-group" style="justify-content:center;">
            <label style="display:inline-flex;align-items:center;gap:8px;font-weight:600;margin-top:20px;cursor:pointer;">
              <input type="checkbox" id="cf-active" ${existing ? (existing.is_active ? "checked" : "") : "checked"} /> Visible on Menu
            </label>
          </div>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:10px;">
          <button type="button" class="btn btn-outline" id="cf-cancel">Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? "Save Changes" : "Create Category"}</button>
        </div>
      </form>
    `
    );
    document.getElementById("cf-cancel").addEventListener("click", closeModal);
    document.getElementById("cat-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const alertEl = document.getElementById("cat-modal-alert");
      const payload = {
        name: document.getElementById("cf-name").value.trim(),
        description: document.getElementById("cf-desc").value.trim(),
        display_order: Number(document.getElementById("cf-order").value),
        is_active: document.getElementById("cf-active").checked,
      };
      try {
        if (isEdit) {
          await KK.api(`/api/admin/categories/${existing.id}`, { method: "PUT", body: payload });
          KK.toast("Category updated.");
        } else {
          await KK.api("/api/admin/categories", { method: "POST", body: payload });
          KK.toast("Category added.");
        }
        closeModal();
        await loadCategoriesAndProducts();
      } catch (err) {
        alertEl.innerHTML = `<div class="alert alert-error">${KK.esc(err.message)}</div>`;
      }
    });
  }

  document.getElementById("btn-add-category").addEventListener("click", () => openCategoryModal(null));

  /* ---------- CUSTOMERS ---------- */
  async function loadCustomers() {
    const res = await KK.api("/api/admin/customers");
    customers = res.customers || [];
    renderCustomersTable();
  }

  function renderCustomersTable() {
    const q = document.getElementById("customers-search").value.trim().toLowerCase();
    const list = customers.filter((c) => {
      if (!q) return true;
      return `${c.full_name} ${c.email} ${c.phone} ${c.city}`.toLowerCase().includes(q);
    });
    const wrap = document.getElementById("admin-customers-table");
    if (!list.length) {
      wrap.innerHTML = `<div style="padding:40px;text-align:center;" class="muted">${customers.length ? "No matching customers." : "No registered customers yet. New sign-ups will appear here automatically."}</div>`;
      return;
    }
    wrap.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Customer</th>
            <th>Phone &amp; City</th>
            <th>Orders</th>
            <th>Total Spent</th>
            <th>Status</th>
            <th>Joined</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${list
            .map(
              (c) => `
            <tr>
              <td><strong>${KK.esc(c.full_name)}</strong><div class="muted" style="font-size:0.78rem;">${KK.esc(c.email)}</div></td>
              <td>${KK.esc(c.phone)}<div class="muted" style="font-size:0.78rem;">${KK.esc(c.city)}</div></td>
              <td class="tabular">${c.order_count}</td>
              <td class="tabular"><strong>${KK.formatPKR(c.total_spent)}</strong></td>
              <td><span class="badge ${c.is_active ? "badge-success" : "badge-danger"}">${c.is_active ? "Active" : "Disabled"}</span></td>
              <td class="muted" style="font-size:0.8rem;">${KK.formatDate(c.created_at)}</td>
              <td>
                <div class="table-actions">
                  <button type="button" class="btn btn-outline btn-sm" data-cust-orders="${c.id}">Orders</button>
                  <button type="button" class="btn ${c.is_active ? "btn-danger" : "btn-emerald"} btn-sm" data-cust-toggle="${c.id}" data-active="${c.is_active ? "1" : "0"}">
                    ${c.is_active ? "Disable" : "Enable"}
                  </button>
                </div>
              </td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;

    wrap.querySelectorAll("[data-cust-orders]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const c = customers.find((x) => x.id === Number(btn.dataset.custOrders));
        const res = await KK.api(`/api/admin/customers/${c.id}/orders`);
        const hist = res.orders || [];
        openModal(
          `Orders by ${c.full_name}`,
          hist.length
            ? hist
                .map(
                  (o) => `
                <div style="border:1px solid var(--kk-border);border-radius:10px;padding:12px;margin-bottom:10px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong class="tabular">${KK.esc(o.order_number)}</strong>
                    <span class="badge ${KK.statusBadgeClass(o.status)}">${KK.esc(o.status)}</span>
                  </div>
                  <div class="muted" style="font-size:0.8rem;margin:4px 0 6px;">${KK.formatDate(o.created_at)} &bull; ${KK.esc(o.payment_method)}</div>
                  <div style="font-size:0.86rem;">${o.items.map((i) => `${i.quantity}× ${KK.esc(i.product_name)}`).join(", ")}</div>
                  <strong class="tabular" style="display:block;margin-top:6px;">${KK.formatPKR(o.total_amount)}</strong>
                </div>
              `
                )
                .join("")
            : `<p class="muted">This customer has not placed any orders yet.</p>`
        );
      });
    });

    wrap.querySelectorAll("[data-cust-toggle]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const currentlyActive = btn.dataset.active === "1";
        try {
          await KK.api(`/api/admin/customers/${btn.dataset.custToggle}/status`, {
            method: "PUT",
            body: { is_active: !currentlyActive },
          });
          KK.toast(!currentlyActive ? "Customer account enabled." : "Customer account disabled.");
          await loadCustomers();
        } catch (err) {
          KK.toast(err.message, "error");
        }
      });
    });
  }

  document.getElementById("customers-search").addEventListener("input", renderCustomersTable);

  /* ---------- SETTINGS ---------- */
  async function loadSettingsForm() {
    const res = await KK.api("/api/settings");
    const s = res.settings;
    document.getElementById("set-name").value = s.restaurant_name || "";
    document.getElementById("set-phone").value = s.phone || "";
    document.getElementById("set-email").value = s.email || "";
    document.getElementById("set-hours").value = s.opening_hours || "";
    document.getElementById("set-address").value = s.address || "";
    document.getElementById("set-tagline").value = s.tagline || "";
    document.getElementById("set-fee").value = s.delivery_fee || "250";
    document.getElementById("set-threshold").value = s.free_delivery_threshold || "3500";
    document.getElementById("set-eta").value = s.estimated_delivery_mins || "35–50";
  }

  document.getElementById("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const alertEl = document.getElementById("settings-alert");
    alertEl.innerHTML = "";
    try {
      await KK.api("/api/admin/settings", {
        method: "PUT",
        body: {
          restaurant_name: document.getElementById("set-name").value.trim(),
          phone: document.getElementById("set-phone").value.trim(),
          email: document.getElementById("set-email").value.trim(),
          opening_hours: document.getElementById("set-hours").value.trim(),
          address: document.getElementById("set-address").value.trim(),
          tagline: document.getElementById("set-tagline").value.trim(),
          delivery_fee: document.getElementById("set-fee").value.trim(),
          free_delivery_threshold: document.getElementById("set-threshold").value.trim(),
          estimated_delivery_mins: document.getElementById("set-eta").value.trim(),
        },
      });
      alertEl.innerHTML = `<div class="alert alert-success">Settings saved and applied across the storefront.</div>`;
    } catch (err) {
      alertEl.innerHTML = `<div class="alert alert-error">${KK.esc(err.message)}</div>`;
    }
  });

  async function refreshTab(tab) {
    try {
      if (tab === "overview") await loadOverview();
      if (tab === "orders") await loadOrders();
      if (tab === "products" || tab === "categories") await loadCategoriesAndProducts();
      if (tab === "customers") await loadCustomers();
      if (tab === "settings") await loadSettingsForm();
    } catch (err) {
      KK.toast(err.message || "Error loading data.", "error");
    }
  }

  await loadOverview();
  await loadCategoriesAndProducts();
})();

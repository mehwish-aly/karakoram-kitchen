/* =====================================================================
   Karakoram Kitchen — Shared Frontend Runtime (Storefront & Customer)
   ===================================================================== */

const KK = (() => {
  const GUEST_CART_KEY = "kk_guest_cart_v1";
  let currentUser = null;
  let currentSettings = {
    restaurant_name: "Karakoram Kitchen",
    phone: "+92 51 844 2910",
    email: "orders@karakoramkitchen.pk",
    address: "House 14, Street 6, F-7/2, Islamabad",
    opening_hours: "Mon – Sun: 12:00 PM – 11:30 PM",
    delivery_fee_num: 250,
    free_delivery_threshold_num: 3500,
    estimated_delivery_mins: "35–50",
  };
  let cachedProducts = new Map();
  let cartState = { items: [], item_count: 0, subtotal: 0, delivery_fee: 0, total: 0, free_delivery_threshold: 3500 };

  const ICONS = {
    mountain: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m8 3 4 8 5-5 5 15H2L8 3z"/></svg>`,
    bag: `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>`,
    search: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`,
    clock: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`,
    plus: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>`,
    close: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>`,
    trash: `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
    menu: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h16"/></svg>`,
    check: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`,
    eye: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>`,
    eyeOff: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><line x1="2" x2="22" y1="2" y2="22"/></svg>`,
    user: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`,
    receipt: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M14 8H8"/><path d="M16 12H8"/><path d="M13 16H8"/></svg>`,
    shield: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
    logout: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/></svg>`,
  };

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatPKR(amount) {
    const n = Number(amount || 0);
    return "PKR " + n.toLocaleString("en-PK");
  }

  function formatDate(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      return d.toLocaleString("en-PK", {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  }

  function statusBadgeClass(status) {
    switch (status) {
      case "Delivered":
        return "badge-success";
      case "Confirmed":
      case "Out for Delivery":
        return "badge-spice";
      case "Preparing":
      case "Pending":
        return "badge-warning";
      case "Cancelled":
        return "badge-danger";
      default:
        return "badge-muted";
    }
  }

  async function api(path, options = {}) {
    const opts = {
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    };
    if (opts.body && typeof opts.body !== "string") {
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, opts);
    let data = {};
    try {
      data = await res.json();
    } catch {
      data = { ok: false, error: "Unexpected server response." };
    }
    if (!res.ok || data.ok === false) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      err.field = data.field || null;
      throw err;
    }
    return data;
  }

  function toast(message, type = "success") {
    let stack = document.getElementById("kk-toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "kk-toast-stack";
      stack.className = "toast-stack";
      document.body.appendChild(stack);
    }
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.innerHTML = `${type === "success" ? ICONS.check : ICONS.close}<span>${esc(message)}</span>`;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(8px)";
      el.style.transition = "0.2s ease";
      setTimeout(() => el.remove(), 220);
    }, 3200);
  }

  /* ---------- Guest Cart Persistence ---------- */
  function readGuestCart() {
    try {
      const parsed = JSON.parse(localStorage.getItem(GUEST_CART_KEY) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function writeGuestCart(items) {
    localStorage.setItem(GUEST_CART_KEY, JSON.stringify(items));
  }

  function clearGuestCart() {
    localStorage.removeItem(GUEST_CART_KEY);
  }

  function computeGuestCartPayload() {
    const items = readGuestCart();
    let subtotal = 0;
    let itemCount = 0;
    const mapped = items.map((it) => {
      const lineTotal = Number(it.price) * Number(it.quantity);
      subtotal += lineTotal;
      itemCount += Number(it.quantity);
      return {
        id: it.product_id,
        product_id: it.product_id,
        name: it.name,
        price: Number(it.price),
        image_url: it.image_url,
        category_name: it.category_name || "",
        serving_size: it.serving_size || "",
        quantity: Number(it.quantity),
        notes: it.notes || "",
        is_available: true,
        line_total: lineTotal,
      };
    });
    const threshold = currentSettings.free_delivery_threshold_num || 3500;
    const deliveryFee = subtotal === 0 || subtotal >= threshold ? 0 : currentSettings.delivery_fee_num || 250;
    return {
      items: mapped,
      item_count: itemCount,
      subtotal,
      delivery_fee: deliveryFee,
      free_delivery_threshold: threshold,
      total: subtotal + deliveryFee,
    };
  }

  async function syncGuestCartOnLogin() {
    const guest = readGuestCart();
    if (!guest.length) return;
    try {
      await api("/api/cart/merge", {
        method: "POST",
        body: {
          items: guest.map((i) => ({
            product_id: i.product_id,
            quantity: i.quantity,
            notes: i.notes || "",
          })),
        },
      });
      clearGuestCart();
    } catch {
      // ignore if merge fails
    }
  }

  async function refreshCart() {
    if (currentUser) {
      const res = await api("/api/cart");
      cartState = res.cart;
    } else {
      cartState = computeGuestCartPayload();
    }
    updateCartBadges();
    renderCartDrawer();
    document.dispatchEvent(new CustomEvent("kk:cart-updated", { detail: cartState }));
    return cartState;
  }

  async function addToCart(product, quantity = 1, notes = "") {
    const p = typeof product === "number" ? cachedProducts.get(product) : product;
    if (!p) {
      toast("Could not find dish details.", "error");
      return;
    }
    if (currentUser) {
      const res = await api("/api/cart", {
        method: "POST",
        body: { product_id: p.id, quantity, notes },
      });
      cartState = res.cart;
    } else {
      const items = readGuestCart();
      const idx = items.findIndex((i) => i.product_id === p.id);
      if (idx >= 0) {
        items[idx].quantity = Math.min(50, Number(items[idx].quantity) + Number(quantity));
        if (notes) items[idx].notes = notes;
      } else {
        items.push({
          product_id: p.id,
          name: p.name,
          price: p.price,
          image_url: p.image_url,
          category_name: p.category_name || "",
          serving_size: p.serving_size || "",
          quantity: Number(quantity),
          notes: notes || "",
        });
      }
      writeGuestCart(items);
      cartState = computeGuestCartPayload();
    }
    updateCartBadges();
    renderCartDrawer();
    document.dispatchEvent(new CustomEvent("kk:cart-updated", { detail: cartState }));
    toast(`Added ${p.name} to your bag.`);
    openCartDrawer();
  }

  async function updateCartQty(itemId, newQty) {
    if (currentUser) {
      const res = await api(`/api/cart/${itemId}`, {
        method: "PUT",
        body: { quantity: newQty },
      });
      cartState = res.cart;
    } else {
      let items = readGuestCart();
      if (newQty <= 0) {
        items = items.filter((i) => i.product_id !== itemId);
      } else {
        const it = items.find((i) => i.product_id === itemId);
        if (it) it.quantity = Math.min(50, newQty);
      }
      writeGuestCart(items);
      cartState = computeGuestCartPayload();
    }
    updateCartBadges();
    renderCartDrawer();
    document.dispatchEvent(new CustomEvent("kk:cart-updated", { detail: cartState }));
  }

  async function removeCartItem(itemId) {
    if (currentUser) {
      const res = await api(`/api/cart/${itemId}`, { method: "DELETE" });
      cartState = res.cart;
    } else {
      const items = readGuestCart().filter((i) => i.product_id !== itemId);
      writeGuestCart(items);
      cartState = computeGuestCartPayload();
    }
    updateCartBadges();
    renderCartDrawer();
    document.dispatchEvent(new CustomEvent("kk:cart-updated", { detail: cartState }));
  }

  function updateCartBadges() {
    document.querySelectorAll("[data-cart-badge]").forEach((el) => {
      const count = cartState.item_count || 0;
      el.textContent = String(count);
      el.style.display = count > 0 ? "inline-flex" : "none";
    });
  }

  /* ---------- Header, Footer & Drawers ---------- */
  function getActiveRoute() {
    const p = window.location.pathname.replace(/\/+$/, "") || "/";
    return p;
  }

  function renderHeader() {
    const mount = document.getElementById("kk-header");
    if (!mount) return;
    const active = getActiveRoute();
    const initials = currentUser
      ? currentUser.full_name
          .split(/\s+/)
          .slice(0, 2)
          .map((s) => s[0] || "")
          .join("")
          .toUpperCase()
      : "";

    const userHtml = currentUser
      ? `
        <div class="user-menu">
          <button type="button" class="user-chip" id="kk-user-toggle" aria-expanded="false">
            <span class="user-avatar">${esc(initials || "U")}</span>
            <span>${esc(currentUser.full_name.split(" ")[0])}</span>
          </button>
          <div class="user-dropdown" id="kk-user-dropdown">
            <div class="dropdown-head">
              <strong>${esc(currentUser.full_name)}</strong>
              <span>${esc(currentUser.email)}</span>
            </div>
            <a class="dropdown-item" href="/orders">${ICONS.receipt} My Orders &amp; Profile</a>
            ${currentUser.role === "admin" ? `<a class="dropdown-item" href="/admin">${ICONS.shield} Admin Dashboard</a>` : ""}
            <button type="button" class="dropdown-item danger" id="kk-logout-btn">${ICONS.logout} Sign Out</button>
          </div>
        </div>`
      : `<a href="/login" class="btn btn-outline btn-sm">Sign In</a>
         <a href="/register" class="btn btn-primary btn-sm">Register</a>`;

    mount.innerHTML = `
      <header class="site-header">
        <div class="container header-inner">
          <a href="/" class="brand">
            <span class="brand-mark">${ICONS.mountain}</span>
            <span class="brand-text">
              <span class="brand-name">Karakoram Kitchen</span>
              <span class="brand-sub">Hunza &amp; Northern Grill</span>
            </span>
          </a>

          <nav class="nav-links" id="kk-nav-links" aria-label="Main navigation">
            <a href="/" class="nav-link ${active === "/" ? "active" : ""}">Home</a>
            <a href="/menu" class="nav-link ${active === "/menu" ? "active" : ""}">Food Menu</a>
            <a href="/cart" class="nav-link ${active === "/cart" ? "active" : ""}">Cart</a>
            ${currentUser ? `<a href="/orders" class="nav-link ${active === "/orders" || active === "/profile" ? "active" : ""}">My Orders</a>` : ""}
            ${currentUser && currentUser.role === "admin" ? `<a href="/admin" class="nav-link">Admin</a>` : ""}
          </nav>

          <div class="header-actions">
            <button type="button" class="icon-btn" id="kk-open-cart" aria-label="Open shopping bag">
              ${ICONS.bag}
              <span class="cart-badge" data-cart-badge style="display:none;">0</span>
            </button>
            ${userHtml}
            <button type="button" class="icon-btn mobile-toggle" id="kk-mobile-toggle" aria-label="Toggle menu">
              ${ICONS.menu}
            </button>
          </div>
        </div>
      </header>
    `;

    document.getElementById("kk-open-cart")?.addEventListener("click", openCartDrawer);
    document.getElementById("kk-mobile-toggle")?.addEventListener("click", () => {
      document.getElementById("kk-nav-links")?.classList.toggle("open");
    });

    const userToggle = document.getElementById("kk-user-toggle");
    const dropdown = document.getElementById("kk-user-dropdown");
    if (userToggle && dropdown) {
      userToggle.addEventListener("click", (e) => {
        e.stopPropagation();
        const open = dropdown.classList.toggle("open");
        userToggle.setAttribute("aria-expanded", String(open));
      });
      document.addEventListener("click", () => dropdown.classList.remove("open"));
    }

    document.getElementById("kk-logout-btn")?.addEventListener("click", async () => {
      await api("/api/auth/logout", { method: "POST" });
      currentUser = null;
      toast("You have been signed out.");
      window.location.href = "/";
    });

    updateCartBadges();
  }

  function renderFooter() {
    const mount = document.getElementById("kk-footer");
    if (!mount) return;
    mount.innerHTML = `
      <footer class="site-footer">
        <div class="container">
          <div class="footer-grid">
            <div>
              <a href="/" class="brand" style="margin-bottom:14px;">
                <span class="brand-mark" style="background:var(--kk-primary);color:#fff;">${ICONS.mountain}</span>
                <span class="brand-text">
                  <span class="brand-name" style="color:#fff;">Karakoram Kitchen</span>
                  <span class="brand-sub" style="color:#f6b394;">Northern Peaks Cuisine</span>
                </span>
              </a>
              <p style="font-size:0.88rem;max-width:320px;margin:0;color:rgba(255,255,255,0.68);">
                ${esc(currentSettings.tagline || "Hand-pleated Hunza dumplings, iron-wok karahis, and charcoal BBQ crafted fresh to order.")}
              </p>
            </div>
            <div>
              <h4>Explore</h4>
              <ul class="footer-links">
                <li><a href="/">Home</a></li>
                <li><a href="/menu">Full Food Menu</a></li>
                <li><a href="/cart">Your Bag</a></li>
                <li><a href="/orders">Track Orders</a></li>
              </ul>
            </div>
            <div>
              <h4>Customer</h4>
              <ul class="footer-links">
                <li><a href="/login">Sign In</a></li>
                <li><a href="/register">Create Account</a></li>
                <li><a href="/checkout">Checkout</a></li>
                <li><a href="/admin">Restaurant Admin</a></li>
              </ul>
            </div>
            <div>
              <h4>Visit &amp; Contact</h4>
              <ul class="footer-links" style="color:rgba(255,255,255,0.72);">
                <li>${esc(currentSettings.address)}</li>
                <li>${esc(currentSettings.phone)}</li>
                <li>${esc(currentSettings.email)}</li>
                <li>${esc(currentSettings.opening_hours)}</li>
              </ul>
            </div>
          </div>
          <div class="footer-bottom">
            <span>&copy; ${new Date().getFullYear()} Karakoram Kitchen. All rights reserved.</span>
            <span>Prepared fresh daily &bull; Delivery in ${esc(currentSettings.estimated_delivery_mins)} mins</span>
          </div>
        </div>
      </footer>
    `;
  }

  function ensureOverlays() {
    if (!document.getElementById("kk-cart-backdrop")) {
      const wrap = document.createElement("div");
      wrap.innerHTML = `
        <div class="drawer-backdrop" id="kk-cart-backdrop"></div>
        <aside class="cart-drawer" id="kk-cart-drawer" aria-label="Shopping bag">
          <div class="drawer-header">
            <h3 class="font-serif" style="font-size:1.3rem;">Your Order Bag</h3>
            <button type="button" class="icon-btn" id="kk-close-cart" aria-label="Close bag">${ICONS.close}</button>
          </div>
          <div class="drawer-body" id="kk-drawer-body"></div>
          <div class="drawer-footer" id="kk-drawer-footer"></div>
        </aside>

        <div class="modal-backdrop" id="kk-dish-modal-backdrop">
          <div class="modal" role="dialog" aria-modal="true" aria-labelledby="kk-dish-modal-title">
            <div class="modal-header">
              <h3 class="font-serif" id="kk-dish-modal-title" style="font-size:1.35rem;">Dish Details</h3>
              <button type="button" class="icon-btn" id="kk-close-dish-modal" aria-label="Close">${ICONS.close}</button>
            </div>
            <div class="modal-body" id="kk-dish-modal-body"></div>
          </div>
        </div>
      `;
      document.body.appendChild(wrap);
      document.getElementById("kk-cart-backdrop").addEventListener("click", closeCartDrawer);
      document.getElementById("kk-close-cart").addEventListener("click", closeCartDrawer);
      document.getElementById("kk-close-dish-modal").addEventListener("click", closeDishModal);
      document.getElementById("kk-dish-modal-backdrop").addEventListener("click", (e) => {
        if (e.target.id === "kk-dish-modal-backdrop") closeDishModal();
      });
    }
  }

  function openCartDrawer() {
    ensureOverlays();
    renderCartDrawer();
    document.getElementById("kk-cart-backdrop").classList.add("open");
    document.getElementById("kk-cart-drawer").classList.add("open");
  }

  function closeCartDrawer() {
    document.getElementById("kk-cart-backdrop")?.classList.remove("open");
    document.getElementById("kk-cart-drawer")?.classList.remove("open");
  }

  function renderCartDrawer() {
    const body = document.getElementById("kk-drawer-body");
    const footer = document.getElementById("kk-drawer-footer");
    if (!body || !footer) return;

    if (!cartState.items || cartState.items.length === 0) {
      body.innerHTML = `
        <div style="text-align:center;padding:48px 16px;">
          <div style="color:var(--kk-ink-subtle);margin-bottom:12px;">${ICONS.bag}</div>
          <h4 style="margin:0 0 6px;color:var(--kk-charcoal);">Your bag is empty</h4>
          <p class="muted" style="font-size:0.88rem;margin:0 0 18px;">Explore our freshly prepared Hunza mains, karahis, and charcoal BBQ.</p>
          <a href="/menu" class="btn btn-primary btn-sm">Browse Food Menu</a>
        </div>
      `;
      footer.innerHTML = "";
      return;
    }

    const remaining = Math.max(0, (cartState.free_delivery_threshold || 3500) - cartState.subtotal);
    body.innerHTML = `
      ${
        remaining > 0
          ? `<div class="free-ship-bar">Add ${formatPKR(remaining)} more for free delivery.</div>`
          : `<div class="free-ship-bar">You have unlocked free delivery on this order!</div>`
      }
      ${cartState.items
        .map(
          (item) => `
        <div class="cart-item-row" style="grid-template-columns:68px 1fr;">
          <img class="cart-thumb" style="width:68px;height:60px;" src="${esc(item.image_url)}" alt="${esc(item.name)}" />
          <div>
            <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;">
              <strong style="font-size:0.9rem;line-height:1.25;color:var(--kk-charcoal);">${esc(item.name)}</strong>
              <button type="button" class="pw-toggle" style="position:static;transform:none;width:28px;height:28px;" data-remove-id="${item.id}" aria-label="Remove">${ICONS.trash}</button>
            </div>
            ${item.notes ? `<div style="font-size:0.76rem;color:var(--kk-ink-subtle);margin-top:2px;">Note: ${esc(item.notes)}</div>` : ""}
            <div style="display:flex;align-items:center;justify-content:space-between;margin-top:8px;">
              <div class="qty-control">
                <button type="button" data-dec-id="${item.id}" data-qty="${item.quantity}">−</button>
                <span>${item.quantity}</span>
                <button type="button" data-inc-id="${item.id}" data-qty="${item.quantity}">+</button>
              </div>
              <strong class="tabular" style="font-size:0.92rem;">${formatPKR(item.line_total)}</strong>
            </div>
          </div>
        </div>
      `
        )
        .join("")}
    `;

    footer.innerHTML = `
      <div class="summary-row"><span>Subtotal</span><strong class="tabular">${formatPKR(cartState.subtotal)}</strong></div>
      <div class="summary-row"><span>Delivery</span><strong class="tabular">${cartState.delivery_fee === 0 ? "Free" : formatPKR(cartState.delivery_fee)}</strong></div>
      <div class="summary-row total"><span>Total</span><span class="tabular">${formatPKR(cartState.total)}</span></div>
      <div style="display:grid;gap:8px;margin-top:14px;">
        <a href="/checkout" class="btn btn-primary btn-block">Proceed to Checkout</a>
        <a href="/cart" class="btn btn-outline btn-block btn-sm">View Full Cart</a>
      </div>
    `;

    body.querySelectorAll("[data-dec-id]").forEach((btn) => {
      btn.addEventListener("click", () => updateCartQty(Number(btn.dataset.decId), Number(btn.dataset.qty) - 1));
    });
    body.querySelectorAll("[data-inc-id]").forEach((btn) => {
      btn.addEventListener("click", () => updateCartQty(Number(btn.dataset.incId), Number(btn.dataset.qty) + 1));
    });
    body.querySelectorAll("[data-remove-id]").forEach((btn) => {
      btn.addEventListener("click", () => removeCartItem(Number(btn.dataset.removeId)));
    });
  }

  function registerProducts(products) {
    products.forEach((p) => cachedProducts.set(p.id, p));
  }

  function renderDishCard(p) {
    cachedProducts.set(p.id, p);
    return `
      <article class="dish-card">
        <div class="dish-media" data-open-dish="${p.id}">
          <img src="${esc(p.image_url)}" alt="${esc(p.name)}" loading="lazy" />
          <div class="dish-badges">
            ${p.is_featured ? `<span class="badge badge-featured">House Favorite</span>` : ""}
            ${p.is_vegetarian ? `<span class="badge badge-veg">Vegetarian</span>` : ""}
          </div>
        </div>
        <div class="dish-body">
          <div class="dish-meta-row">
            <span>${esc(p.category_name)}</span>
            <span style="display:inline-flex;align-items:center;gap:4px;">${ICONS.clock} ${p.prep_time_mins} min</span>
          </div>
          <h3 class="dish-title" data-open-dish="${p.id}">${esc(p.name)}</h3>
          <p class="dish-desc">${esc(p.description)}</p>
          <div class="dish-footer">
            <div class="dish-price"><small>PKR</small>${Number(p.price).toLocaleString("en-PK")}</div>
            <button type="button" class="btn btn-primary btn-sm" data-quick-add="${p.id}">
              ${ICONS.plus} Add
            </button>
          </div>
        </div>
      </article>
    `;
  }

  function bindDishCardEvents(container) {
    container.querySelectorAll("[data-quick-add]").forEach((btn) => {
      btn.addEventListener("click", () => addToCart(Number(btn.dataset.quickAdd), 1));
    });
    container.querySelectorAll("[data-open-dish]").forEach((el) => {
      el.addEventListener("click", () => openDishModal(Number(el.dataset.openDish)));
    });
  }

  function openDishModal(productId) {
    const p = cachedProducts.get(productId);
    if (!p) return;
    ensureOverlays();
    document.getElementById("kk-dish-modal-title").textContent = p.name;
    const body = document.getElementById("kk-dish-modal-body");
    let qty = 1;

    body.innerHTML = `
      <img class="dish-modal-img" src="${esc(p.image_url)}" alt="${esc(p.name)}" />
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
        <span class="badge badge-muted">${esc(p.category_name)}</span>
        <span class="badge badge-muted">${ICONS.clock} ${p.prep_time_mins} mins</span>
        <span class="badge badge-spice">Spice: ${esc(p.spice_level)}</span>
        <span class="badge badge-muted">${esc(p.serving_size || "1 Serving")}</span>
        ${p.is_vegetarian ? `<span class="badge badge-veg">Vegetarian</span>` : ""}
      </div>
      <p style="margin:0 0 18px;color:var(--kk-ink-muted);line-height:1.6;">${esc(p.description)}</p>
      <div class="form-group" style="margin-bottom:18px;">
        <label class="form-label" for="kk-dish-notes">Special cooking instructions (optional)</label>
        <input id="kk-dish-notes" class="form-control" maxlength="240" placeholder="e.g., Less spicy, extra mint chutney, no onions" />
      </div>
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;padding-top:14px;border-top:1px solid var(--kk-border);">
        <div class="qty-control">
          <button type="button" id="kk-modal-dec">−</button>
          <span id="kk-modal-qty">1</span>
          <button type="button" id="kk-modal-inc">+</button>
        </div>
        <button type="button" class="btn btn-primary btn-lg" id="kk-modal-add">
          Add to Bag &bull; <span id="kk-modal-total" class="tabular">${formatPKR(p.price)}</span>
        </button>
      </div>
    `;

    const qtyEl = document.getElementById("kk-modal-qty");
    const totalEl = document.getElementById("kk-modal-total");
    const sync = () => {
      qtyEl.textContent = String(qty);
      totalEl.textContent = formatPKR(p.price * qty);
    };
    document.getElementById("kk-modal-dec").addEventListener("click", () => {
      qty = Math.max(1, qty - 1);
      sync();
    });
    document.getElementById("kk-modal-inc").addEventListener("click", () => {
      qty = Math.min(50, qty + 1);
      sync();
    });
    document.getElementById("kk-modal-add").addEventListener("click", async () => {
      const notes = document.getElementById("kk-dish-notes").value.trim();
      closeDishModal();
      await addToCart(p, qty, notes);
    });

    document.getElementById("kk-dish-modal-backdrop").classList.add("open");
  }

  function closeDishModal() {
    document.getElementById("kk-dish-modal-backdrop")?.classList.remove("open");
  }

  async function init(options = {}) {
    ensureOverlays();
    try {
      const [settingsRes, meRes] = await Promise.all([
        api("/api/settings"),
        api("/api/auth/me"),
      ]);
      currentSettings = { ...currentSettings, ...settingsRes.settings };
      currentUser = meRes.user;
    } catch {
      // keep defaults
    }
    if (!options.skipChrome) {
      renderHeader();
      renderFooter();
    }
    await refreshCart();
    return { user: currentUser, settings: currentSettings, cart: cartState };
  }

  return {
    ICONS,
    esc,
    formatPKR,
    formatDate,
    statusBadgeClass,
    api,
    toast,
    init,
    getUser: () => currentUser,
    setUser: (u) => {
      currentUser = u;
      renderHeader();
    },
    getSettings: () => currentSettings,
    getCart: () => cartState,
    refreshCart,
    syncGuestCartOnLogin,
    addToCart,
    updateCartQty,
    removeCartItem,
    registerProducts,
    renderDishCard,
    bindDishCardEvents,
    openCartDrawer,
    closeCartDrawer,
    openDishModal,
  };
})();

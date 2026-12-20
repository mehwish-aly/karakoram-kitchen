# Karakoram Kitchen — Online Food Ordering Website

A full-stack, responsive online food ordering website and restaurant admin dashboard built for **Karakoram Kitchen** (Authentic Gilgit-Baltistan, Hunza & Northern Pakistani Cuisine).

## Zero External Dependencies
Runs out of the box using only **Python 3** standard library modules (`http.server`, `sqlite3`, `hashlib`, `hmac`, `secrets`, `json`) — no `pip install` or `npm install` required.

## Quick Start

### Windows
Double-click `start.bat`, or run in terminal:
```powershell
python server.py
```

### macOS / Linux
```bash
chmod +x start.sh
./start.sh
```

Then open your browser:
- **Storefront Home:** `http://127.0.0.1:8000`
- **Food Menu:** `http://127.0.0.1:8000/menu`
- **Sign In / Register:** `http://127.0.0.1:8000/login` & `http://127.0.0.1:8000/register`
- **Shopping Bag / Checkout:** `http://127.0.0.1:8000/cart` & `http://127.0.0.1:8000/checkout`
- **My Orders & Profile:** `http://127.0.0.1:8000/orders`
- **Admin Dashboard:** `http://127.0.0.1:8000/admin`

## Default Admin Account
The SQLite database (`data/karakoram_kitchen.db`) is automatically initialized on first launch with one administrator account:
- **Email:** `admin@karakoramkitchen.pk`
- **Password:** `Karakoram@2026`

You can customize these credentials before first run using environment variables `KK_ADMIN_EMAIL` and `KK_ADMIN_PASSWORD`.

## Included Features
1. **Login & Registration**
   - Full customer registration (Full Name, Email, Phone, Delivery Address, City, Password, Confirm Password).
   - Live password strength meter, show/hide toggles, client-side + server-side validation.
   - Secure PBKDF2-SHA256 password hashing (210,000 iterations) & HttpOnly session cookies.
   - Customer profile editor and password change inside `/orders`.
2. **Food Menu**
   - Authentic local studio food photographs (stored in `static/images/`, works offline).
   - Live search, category pills, spice level filter, vegetarian filter, sorting.
   - Dish details modal with special cooking notes & quantity selector.
3. **Cart & Checkout**
   - Slide-over order bag drawer on every page + dedicated `/cart` page.
   - Guest cart persists in `localStorage` and automatically merges into the customer's SQLite cart on login/registration.
   - Delivery vs. Restaurant Pickup, free delivery threshold progress, payment method selection (`Cash on Delivery`, `Bank Transfer / Raast`, `Card on Delivery`), and live order tracking timeline.
4. **Admin Dashboard (`/admin`)**
   - **Overview:** Live revenue, order counts, active menu count, customer count, order status breakdown, and category performance bars (zero dummy orders/customers).
   - **Products:** Add/Edit/Delete dishes with real **image file upload** (`/static/uploads/`), availability & featured toggles.
   - **Categories:** Add/Edit/Delete categories with display order and active visibility control.
   - **Customers:** Inspect registered customers, view each customer's order history, enable/disable accounts.
   - **Orders:** Search/filter orders, inspect full itemized receipts, and update live status.
   - **Settings:** Update restaurant contact info, delivery fee, free delivery threshold, hours, and tagline.

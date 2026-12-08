# Retail Analytics UI Design System

## Brand Palette (Blue, White & Purple)
- Primary Blue: `#2563eb`
- Royal Purple Accent: `#7c3aed`
- Indigo Bridge: `#6366f1`
- Light Surface: `#ffffff` / `#f4f7fb`
- Dark Surface: `#0f172a` / `#1e293b`

## Typography
- Headings & Body: `Plus Jakarta Sans`, `Inter`, sans-serif
- Numeric Metrics & IDs: `JetBrains Mono`, monospace (tabular-nums)

## Layout Architecture
- Fixed collapsible left sidebar (`260px` desktop, slide-over drawer on mobile)
- Sticky top bar (`64px`) with global search, theme toggle, live DB badge, and admin profile
- Modular filter bar (`Module 8`) binding `start_date`, `end_date`, `category`, `customer_id`, `region`, `payment_method` to Flask REST endpoints
- Responsive 12-column Bootstrap 5 grid for KPI cards, Plotly interactive charts, and searchable tables
